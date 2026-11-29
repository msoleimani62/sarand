//! Binary detection and line counting.
//!
//! Mirrors the exact heuristic the old pure-Python implementation used,
//! so report numbers stay identical when the Rust core is present vs.
//! when sarand falls back to pure Python (no silent behavior drift).
//!
//! این ماژول دقیقاً همان هیوریستیک نسخه‌ی خالص-پایتونی قبلی را تکرار
//! می‌کند، تا وقتی هسته‌ی Rust فعال است یا وقتی sarand به پایتون خالص
//! برمی‌گردد، اعداد گزارش یکسان بمانند (بدون انحراف رفتاری خاموش).

use std::fs::File;
use std::io::{BufRead, BufReader, Read};
use std::path::Path;

/// Line-count breakdown for a single text file.
#[derive(Debug, Default, Clone, Copy)]
pub struct LineCounts {
    pub total: u64,
    pub code: u64,
    pub comment: u64,
    pub blank: u64,
}

/// Sample the first N bytes and look for a NUL byte -- same heuristic
/// as `is_binary()` in the old Python `utils/fs.py`.
pub fn is_binary(path: &Path, sample_size: usize) -> bool {
    let file = match File::open(path) {
        Ok(f) => f,
        Err(_) => return true,
    };
    let mut buf = vec![0u8; sample_size];
    let mut reader = file.take(sample_size as u64);
    let read = match reader.read(&mut buf) {
        Ok(n) => n,
        Err(_) => return true,
    };
    buf[..read].contains(&0u8)
}

/// Count total/code/comment/blank lines for a (already known non-binary) file.
///
/// A line is: blank (empty after trim), comment (starts with `#` or
/// `//` after trim), otherwise code. Invalid UTF-8 bytes are replaced,
/// never causing a hard failure (matches Python's `errors="replace"`).
pub fn count_lines(path: &Path) -> LineCounts {
    let file = match File::open(path) {
        Ok(f) => f,
        Err(_) => return LineCounts::default(),
    };
    let mut reader = BufReader::new(file);
    let mut counts = LineCounts::default();
    let mut raw: Vec<u8> = Vec::new();

    // Lines end at `\n` only (a `\r` before it is trimmed away like any other
    // whitespace), and invalid UTF-8 is replaced, so the line is still counted:
    // this is exactly what the Python fallback does with `newline="\n"` and
    // `errors="replace"` (SAR-10). `BufRead::lines()` used to drop such a line.
    // خط فقط با `\n` تمام می‌شود و UTF-8 نامعتبر جایگزین می‌شود تا خط شمرده شود؛
    // دقیقاً مثل fallback پایتون. `lines()` چنین خطی را کنار می‌گذاشت.
    loop {
        raw.clear();
        match reader.read_until(b'\n', &mut raw) {
            Ok(0) | Err(_) => break,
            Ok(_) => {}
        }
        let line = String::from_utf8_lossy(&raw);
        counts.total += 1;
        let trimmed = line.trim();
        if trimmed.is_empty() {
            counts.blank += 1;
        } else if trimmed.starts_with('#') || trimmed.starts_with("//") {
            counts.comment += 1;
        } else {
            counts.code += 1;
        }
    }
    counts
}

#[cfg(test)]
#[path = "linecount_tests.rs"]
mod tests;
