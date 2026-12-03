//! hsg_pkg extract <pkg> <out_dir> [--skip <in-package path>]...
//! Port of Pkg._init/_table/_stream/extract in tools/hsg_setup.py. The retail key comes from the
//! HSG_PKG_KEY environment variable (32 hex chars); it is never part of the source or the binary.
use aes::cipher::{KeyIvInit, StreamCipher};
use rayon::prelude::*;
use sha1::{Digest, Sha1};
use std::collections::{HashMap, HashSet};
use std::fs::{self, File};
use std::path::{Path, PathBuf};

#[cfg(unix)]
use std::os::unix::fs::FileExt;
#[cfg(windows)]
use std::os::windows::fs::FileExt;

type Aes128Ctr = ctr::Ctr128BE<aes::Aes128>;
const CHUNK: u64 = 4 << 20;

#[cfg(windows)]
fn read_at(f: &File, buf: &mut [u8], off: u64) -> std::io::Result<usize> {
    f.seek_read(buf, off)
}
#[cfg(unix)]
fn read_at(f: &File, buf: &mut [u8], off: u64) -> std::io::Result<usize> {
    f.read_at(buf, off)
}
#[cfg(windows)]
fn write_at(f: &File, buf: &[u8], off: u64) -> std::io::Result<usize> {
    f.seek_write(buf, off)
}
#[cfg(unix)]
fn write_at(f: &File, buf: &[u8], off: u64) -> std::io::Result<usize> {
    f.write_at(buf, off)
}

fn read_full(f: &File, buf: &mut [u8], mut off: u64) -> std::io::Result<usize> {
    let mut got = 0;
    while got < buf.len() {
        let n = read_at(f, &mut buf[got..], off)?;
        if n == 0 {
            break;
        }
        got += n;
        off += n as u64;
    }
    Ok(got)
}

fn write_full(f: &File, mut buf: &[u8], mut off: u64) -> std::io::Result<()> {
    while !buf.is_empty() {
        let n = write_at(f, buf, off)?;
        buf = &buf[n..];
        off += n as u64;
    }
    Ok(())
}

struct Pkg {
    f: File,
    name: String,
    data_off: u64,
    data_size: u64,
    digest: [u8; 16],
    riv: [u8; 16],
    debug: bool,
    key: Option<[u8; 16]>,
}

struct Item {
    name: String,
    off: u64,
    size: u64,
    typ: u32,
}

impl Pkg {
    fn open(path: &str, key: Option<[u8; 16]>) -> Result<(Pkg, Vec<Item>), String> {
        let base = Path::new(path).file_name().map(|s| s.to_string_lossy().into_owned()).unwrap_or_default();
        let f = File::open(path).map_err(|e| format!("{}: {}", base, e))?;
        let mut h = vec![0u8; 0xC0];
        let n = read_full(&f, &mut h, 0).map_err(|e| e.to_string())?;
        if n < 0xA0 || &h[..4] != b"\x7fPKG" {
            return Err(format!("{} is damaged or not a PS3 package (it does not start like a .pkg).", base));
        }
        let rev = u16::from_be_bytes([h[4], h[5]]);
        let ptype = u16::from_be_bytes([h[6], h[7]]);
        let item_count = u32::from_be_bytes(h[0x14..0x18].try_into().unwrap()) as u64;
        let total = u64::from_be_bytes(h[0x18..0x20].try_into().unwrap());
        let data_off = u64::from_be_bytes(h[0x20..0x28].try_into().unwrap());
        let data_size = u64::from_be_bytes(h[0x28..0x30].try_into().unwrap());
        if ptype != 1 {
            return Err(format!("{} is damaged or not a PS3 package (type {}).", base, ptype));
        }
        let have = f.metadata().map_err(|e| e.to_string())?.len();
        if have < total {
            return Err(format!("{} is damaged: only {} of {} bytes are there.", base, have, total));
        }
        let debug = rev == 0;
        if !debug && key.is_none() {
            return Err("HSG_PKG_KEY is not set (32 hex characters expected)".into());
        }
        let p = Pkg {
            f,
            name: base.clone(),
            data_off,
            data_size,
            digest: h[0x60..0x70].try_into().unwrap(),
            riv: h[0x70..0x80].try_into().unwrap(),
            debug,
            key,
        };
        let n = data_size.min(item_count * 0x20 + (1 << 20));
        let t = p.stream(0, n)?;
        let mut items = Vec::new();
        for i in 0..item_count as usize {
            if t.len() < (i + 1) * 0x20 {
                return Err(format!("{} is damaged (its file list is cut short).", base));
            }
            let e = &t[i * 0x20..(i + 1) * 0x20];
            let no = u32::from_be_bytes(e[0..4].try_into().unwrap()) as usize;
            let ns = u32::from_be_bytes(e[4..8].try_into().unwrap()) as usize;
            let fo = u64::from_be_bytes(e[8..16].try_into().unwrap());
            let fs = u64::from_be_bytes(e[16..24].try_into().unwrap());
            let flags = u32::from_be_bytes(e[24..28].try_into().unwrap());
            let nm = t.get(no..(no + ns).min(t.len())).unwrap_or(&[]);
            if nm.is_empty() || nm.iter().any(|&c| !(0x20..=0x7E).contains(&c)) {
                return Err(format!("{} is damaged or not a PS3 package (its file list is unreadable).", base));
            }
            items.push(Item { name: String::from_utf8_lossy(nm).into_owned(), off: fo, size: fs, typ: flags & 0xFF });
        }
        Ok((p, items))
    }

    /// Decrypt `buf` (read from the data area at block-aligned position blk*16) in place.
    fn crypt(&self, buf: &mut [u8], blk: u64) {
        if !self.debug {
            let iv = (u128::from_be_bytes(self.riv).wrapping_add(blk as u128)).to_be_bytes();
            let mut c = Aes128Ctr::new(&self.key.unwrap().into(), &iv.into());
            c.apply_keystream(buf);
        } else {
            let qa = &self.digest;
            let mut k = [0u8; 0x40];
            k[0..8].copy_from_slice(&qa[0..8]);
            k[8..16].copy_from_slice(&qa[0..8]);
            k[16..24].copy_from_slice(&qa[8..16]);
            k[24..32].copy_from_slice(&qa[8..16]);
            for (i, b) in buf.chunks_mut(16).enumerate() {
                k[0x38..0x40].copy_from_slice(&(blk.wrapping_add(i as u64)).to_be_bytes());
                let d = Sha1::digest(k);
                for (x, y) in b.iter_mut().zip(d.iter()) {
                    *x ^= *y;
                }
            }
        }
    }

    /// Decrypted bytes [start, start+length) of the data area (shorter if the file ends first).
    fn stream(&self, start: u64, length: u64) -> Result<Vec<u8>, String> {
        if length == 0 {
            return Ok(vec![]);
        }
        let blk = start / 16;
        let pre = (start - blk * 16) as usize;
        let nb = (pre as u64 + length + 15) / 16;
        let mut raw = vec![0u8; (nb * 16) as usize];
        let got = read_full(&self.f, &mut raw, self.data_off + blk * 16).map_err(|e| e.to_string())?;
        raw.truncate(got);
        self.crypt(&mut raw, blk);
        let end = (pre + length as usize).min(raw.len());
        Ok(raw[pre.min(end)..end].to_vec())
    }
}

/// Same rules as Pkg.extract: drop "", ".", "..", drive parts.
fn clean_parts(name: &str) -> Vec<String> {
    name.replace('\\', "/")
        .split('/')
        .filter(|p| {
            if p.is_empty() || *p == "." || *p == ".." {
                return false;
            }
            let b = p.as_bytes();
            !(b.len() >= 2 && b[1] == b':' && b[0].is_ascii_alphabetic())
        })
        .map(|s| s.to_string())
        .collect()
}

struct Job {
    file: usize,
    off: u64, // offset inside the file
}

fn run(pkg_path: &str, out_dir: &str, skip: &HashSet<String>) -> Result<u64, String> {
    let key = match std::env::var("HSG_PKG_KEY") {
        Ok(h) if !h.trim().is_empty() => {
            let h = h.trim();
            if h.len() != 32 || !h.is_ascii() {
                return Err("HSG_PKG_KEY must be 32 hex characters".into());
            }
            let mut k = [0u8; 16];
            for i in 0..16 {
                k[i] = u8::from_str_radix(&h[i * 2..i * 2 + 2], 16).map_err(|_| "HSG_PKG_KEY is not hex".to_string())?;
            }
            Some(k)
        }
        _ => None,
    };
    let (pkg, items) = Pkg::open(pkg_path, key)?;
    fs::create_dir_all(out_dir).map_err(|e| format!("{}: {}", out_dir, e))?;
    let base: PathBuf = fs::canonicalize(out_dir).map_err(|e| e.to_string())?;

    // Plan sequentially: directories, then the final writer of each destination path.
    let mut count = 0u64;
    let mut last: HashMap<PathBuf, usize> = HashMap::new();
    let mut plan: Vec<(usize, PathBuf)> = Vec::new();
    for (i, it) in items.iter().enumerate() {
        let parts = clean_parts(&it.name);
        if parts.is_empty() || skip.contains(&parts.join("/")) {
            continue;
        }
        let mut dst = base.clone();
        for p in &parts {
            dst.push(p);
        }
        if it.typ == 4 {
            fs::create_dir_all(&dst).map_err(|e| format!("{}: {}", dst.display(), e))?;
            continue;
        }
        if let Some(d) = dst.parent() {
            fs::create_dir_all(d).map_err(|e| format!("{}: {}", d.display(), e))?;
        }
        last.insert(dst.clone(), plan.len());
        plan.push((i, dst));
        count += 1;
    }
    let mut files: Vec<(usize, File)> = Vec::new();
    let mut jobs: Vec<Job> = Vec::new();
    for (pi, (i, dst)) in plan.iter().enumerate() {
        if last[dst] != pi {
            continue;
        }
        let it = &items[*i];
        let f = File::create(dst).map_err(|e| format!("{}: {}", dst.display(), e))?;
        if it.size > 0 {
            f.set_len(it.size).map_err(|e| format!("{}: {}", dst.display(), e))?;
            let fi = files.len();
            let mut o = 0;
            while o < it.size {
                jobs.push(Job { file: fi, off: o });
                o += CHUNK;
            }
        }
        files.push((*i, f));
    }
    let res: Result<(), String> = jobs.par_iter().try_for_each(|j| {
        let (ii, out) = &files[j.file];
        let it = &items[*ii];
        let len = CHUNK.min(it.size - j.off);
        let start = it.off + j.off; // offset in the data area
        let blk = start / 16;
        let pre = (start - blk * 16) as usize;
        let nb = ((pre as u64 + len + 15) / 16) as usize;
        let mut raw = vec![0u8; nb * 16];
        let got = read_full(&pkg.f, &mut raw, pkg.data_off + blk * 16).map_err(|e| e.to_string())?;
        if got < pre + len as usize {
            return Err(format!("{} is damaged: {} is cut short. Download it again.", pkg.name, it.name));
        }
        raw.truncate(got);
        pkg.crypt(&mut raw, blk);
        write_full(out, &raw[pre..pre + len as usize], j.off).map_err(|e| format!("{}: {}", it.name, e))
    });
    res?;
    let _ = pkg.data_size;
    files.into_par_iter().for_each(drop); // close handles in parallel
    Ok(count)
}

fn main() {
    let a: Vec<String> = std::env::args().skip(1).collect();
    if a.len() < 3 || a[0] != "extract" {
        eprintln!("usage: hsg_pkg extract <pkg> <out_dir> [--skip <in-package path>]...");
        std::process::exit(2);
    }
    let mut skip = HashSet::new();
    let mut i = 3;
    while i < a.len() {
        if a[i] == "--skip" && i + 1 < a.len() {
            skip.insert(a[i + 1].clone());
            i += 2;
        } else {
            eprintln!("unknown argument {}", a[i]);
            std::process::exit(2);
        }
    }
    match run(&a[1], &a[2], &skip) {
        Ok(n) => println!("{}", n),
        Err(e) => {
            eprintln!("{}", e);
            std::process::exit(1);
        }
    }
}
