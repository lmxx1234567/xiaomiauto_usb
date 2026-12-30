// Isolated synthetic binary frame writer. No networking, queue or persistence.
use std::{
    env,
    fs::File,
    io::{self, Read, Write},
};

fn main() -> io::Result<()> {
    let a: Vec<String> = env::args().collect();
    assert_eq!(a.len(), 5);
    let width: usize = a[3].parse().unwrap();
    assert!(width == 1048576 || width == 4194304);
    assert!(a[2].bytes().all(|b| b.is_ascii_alphanumeric() || b"+/=".contains(&b)));
    assert!(a[4] == "packed" || a[4] == "segmented");
    let mut src = File::open(&a[1])?;
    let mut out = File::options().write(true).open("/dev/stdout")?;
    let mut buf = vec![0u8; width];
    let mut off = 0u64;
    loop {
        let mut n = 0;
        while n < width {
            let k = src.read(&mut buf[n..])?;
            if k == 0 {
                break;
            }
            n += k;
        }
        if n == 0 {
            break;
        }
        let header = format!(
            "{{\"op\":\"put\",\"manifest\":\"{}\",\"name\":\"clip.mp4\",\"offset\":{}}}",
            a[2], off
        );
        let mut prefix = [0u8; 13];
        prefix[..5].copy_from_slice(b"XUB1\n");
        prefix[5..9].copy_from_slice(&(header.len() as u32).to_be_bytes());
        prefix[9..].copy_from_slice(&(n as u32).to_be_bytes());
        if a[4] == "packed" {
            let mut frame = Vec::with_capacity(13 + header.len() + n);
            frame.extend_from_slice(&prefix);
            frame.extend_from_slice(header.as_bytes());
            frame.extend_from_slice(&buf[..n]);
            out.write_all(&frame)?;
        } else {
            out.write_all(&prefix)?;
            out.write_all(header.as_bytes())?;
            out.write_all(&buf[..n])?;
        }
        off += n as u64;
    }
    Ok(())
}
