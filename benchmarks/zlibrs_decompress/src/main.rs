use std::io::{Read, Write};

fn main() {
    let mut input = Vec::new();
    std::io::stdin().read_to_end(&mut input).unwrap();
    let cap: usize = std::env::args()
        .nth(1)
        .and_then(|s| s.parse().ok())
        .unwrap_or(input.len() * 1032 + 65536);
    let mut out = vec![0u8; cap];
    let (decoded, rc) = zlib_rs::decompress_slice(&mut out, &input, zlib_rs::InflateConfig::default());
    assert_eq!(rc, zlib_rs::ReturnCode::Ok, "rc={rc:?}");
    std::io::stdout().write_all(decoded).unwrap();
}
