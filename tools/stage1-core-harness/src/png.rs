//! 极简 PNG 解码器（**自己写**，harness 刻意零外部依赖）。
//!
//! ⚠️ **只覆盖本仓语料生成器产出的那一类 PNG**：
//!   `Scripts/stage0-corpus.py` 的 `make_png()` 产出的是
//!   **8 位 RGBA（color type 6）、无隔行、每行 filter type 0**、
//!   **zlib 包着 stored（未压缩）deflate 块**的 PNG
//!   （生成器自己写 stored 块是为了让语料 hash 跨 zlib 实现字节确定）。
//!   ⇒ 本解码器**只实现 stored deflate**；遇到其它 deflate 块类型会**明确报错**，
//!   不做「尽力而为」（失败要响亮）。
//!
//! ⚠️ **PNG 的 5 种行过滤器全部实现**（None / Sub / Up / Average / Paeth）
//!   —— 生成器只用 None，但实现了全部 ⇒ 换生成器不必改这里。

use std::fmt;

/// PNG 解码失败。
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct PngError {
    pub message: String,
}

impl fmt::Display for PngError {
    fn fmt(&self, f: &mut fmt::Formatter<'_>) -> fmt::Result {
        f.write_str(&self.message)
    }
}

impl std::error::Error for PngError {}

/// 解码后的 RGBA8 图像。
#[derive(Debug, Clone, PartialEq, Eq)]
pub struct Rgba8Image {
    pub width: usize,
    pub height: usize,
    /// RGBA8 像素（长度 = `width * height * 4`）。
    pub pixels: Vec<u8>,
}

const PNG_SIGNATURE: [u8; 8] = [137, 80, 78, 71, 13, 10, 26, 10];

/// 解码一个 PNG（**只支持 8 位 RGBA / 无隔行**）。
pub fn decode_png(data: &[u8]) -> Result<Rgba8Image, PngError> {
    if data.len() < PNG_SIGNATURE.len() || data[..PNG_SIGNATURE.len()] != PNG_SIGNATURE {
        return Err(PngError {
            message: "not a PNG (bad signature)".to_string(),
        });
    }

    let mut pos = PNG_SIGNATURE.len();
    let mut width = 0usize;
    let mut height = 0usize;
    let mut idat: Vec<u8> = Vec::new();
    let mut saw_ihdr = false;

    while pos + 8 <= data.len() {
        let len =
            u32::from_be_bytes([data[pos], data[pos + 1], data[pos + 2], data[pos + 3]]) as usize;
        let kind = &data[pos + 4..pos + 8];
        pos += 8;
        if pos + len + 4 > data.len() {
            return Err(PngError {
                message: format!("truncated chunk at byte {pos}"),
            });
        }
        let body = &data[pos..pos + len];
        pos += len + 4; // 跳过 CRC（本解码器不校验 CRC）

        match kind {
            b"IHDR" => {
                if len < 13 {
                    return Err(PngError {
                        message: "IHDR too short".to_string(),
                    });
                }
                width = u32::from_be_bytes([body[0], body[1], body[2], body[3]]) as usize;
                height = u32::from_be_bytes([body[4], body[5], body[6], body[7]]) as usize;
                let bit_depth = body[8];
                let color_type = body[9];
                let interlace = body[12];
                if bit_depth != 8 || color_type != 6 {
                    return Err(PngError {
                        message: format!(
                            "unsupported PNG: bit_depth={bit_depth} color_type={color_type} (need 8 / 6=RGBA)"
                        ),
                    });
                }
                if interlace != 0 {
                    return Err(PngError {
                        message: "interlaced PNG is not supported".to_string(),
                    });
                }
                saw_ihdr = true;
            }
            b"IDAT" => idat.extend_from_slice(body),
            b"IEND" => break,
            _ => {}
        }
    }

    if !saw_ihdr {
        return Err(PngError {
            message: "PNG without IHDR".to_string(),
        });
    }
    if width == 0 || height == 0 {
        return Err(PngError {
            message: "PNG with zero dimension".to_string(),
        });
    }

    let raw = inflate_stored(&idat)?;
    let pixels = unfilter(&raw, width, height, 4)?;
    Ok(Rgba8Image {
        width,
        height,
        pixels,
    })
}

/// 解 zlib 容器（2 字节头 + deflate + 4 字节 Adler-32）⇒ 原始扫描线数据。
fn inflate_stored(data: &[u8]) -> Result<Vec<u8>, PngError> {
    if data.len() < 6 {
        return Err(PngError {
            message: "zlib stream too short".to_string(),
        });
    }
    let cmf = data[0];
    let flg = data[1];
    if cmf & 0x0F != 8 {
        return Err(PngError {
            message: format!("unsupported zlib compression method {}", cmf & 0x0F),
        });
    }
    if ((cmf as u16) << 8 | flg as u16) % 31 != 0 {
        return Err(PngError {
            message: "bad zlib header check bits".to_string(),
        });
    }
    if flg & 0x20 != 0 {
        return Err(PngError {
            message: "zlib preset dictionary is not supported".to_string(),
        });
    }

    let mut out = Vec::new();
    let mut pos = 2usize;
    loop {
        if pos >= data.len() {
            return Err(PngError {
                message: "truncated deflate stream".to_string(),
            });
        }
        let header = data[pos];
        pos += 1;
        let final_block = header & 0x01 != 0;
        let btype = (header >> 1) & 0x03;
        if btype != 0 {
            return Err(PngError {
                message: format!(
                    "unsupported deflate block type {btype} (本解码器只支持 stored 块 —— 语料生成器只产 stored)"
                ),
            });
        }
        if pos + 4 > data.len() {
            return Err(PngError {
                message: "truncated stored block header".to_string(),
            });
        }
        let len = u16::from_le_bytes([data[pos], data[pos + 1]]) as usize;
        let nlen = u16::from_le_bytes([data[pos + 2], data[pos + 3]]) as usize;
        pos += 4;
        if len != (!nlen) & 0xFFFF {
            return Err(PngError {
                message: "stored block length check failed".to_string(),
            });
        }
        if pos + len > data.len() {
            return Err(PngError {
                message: "truncated stored block payload".to_string(),
            });
        }
        out.extend_from_slice(&data[pos..pos + len]);
        pos += len;
        if final_block {
            break;
        }
    }
    Ok(out)
}

/// 还原 PNG 的行过滤器 ⇒ 像素字节。
fn unfilter(raw: &[u8], width: usize, height: usize, bpp: usize) -> Result<Vec<u8>, PngError> {
    let stride = width * bpp;
    let expected = (stride + 1) * height;
    if raw.len() < expected {
        return Err(PngError {
            message: format!("raw scanline data too short: {} < {expected}", raw.len()),
        });
    }

    let mut out = vec![0u8; stride * height];
    for y in 0..height {
        let filter = raw[y * (stride + 1)];
        let src = &raw[y * (stride + 1) + 1..y * (stride + 1) + 1 + stride];
        let (prev_row, cur_row) = out.split_at_mut(y * stride);
        let prev = if y == 0 {
            &[][..]
        } else {
            &prev_row[(y - 1) * stride..]
        };
        let cur = &mut cur_row[..stride];

        for x in 0..stride {
            let a = if x >= bpp { cur[x - bpp] } else { 0 };
            let b = if y > 0 { prev[x] } else { 0 };
            let c = if x >= bpp && y > 0 { prev[x - bpp] } else { 0 };
            cur[x] = match filter {
                0 => src[x],
                1 => src[x].wrapping_add(a),
                2 => src[x].wrapping_add(b),
                3 => src[x].wrapping_add(((a as u16 + b as u16) / 2) as u8),
                4 => src[x].wrapping_add(paeth(a, b, c)),
                other => {
                    return Err(PngError {
                        message: format!("unknown PNG filter type {other}"),
                    });
                }
            };
        }
    }
    Ok(out)
}

fn paeth(a: u8, b: u8, c: u8) -> u8 {
    let p = a as i16 + b as i16 - c as i16;
    let pa = (p - a as i16).abs();
    let pb = (p - b as i16).abs();
    let pc = (p - c as i16).abs();
    if pa <= pb && pa <= pc {
        a
    } else if pb <= pc {
        b
    } else {
        c
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// 造一个 2×2 的 RGBA PNG（filter 0 + stored deflate）—— 与生成器的输出同形。
    fn tiny_png() -> Vec<u8> {
        let mut raw = Vec::new();
        // 每行 2 个像素 × 4 字节 = 8 字节
        for row in [
            [10u8, 20, 30, 255, 11, 21, 31, 255],
            [40, 50, 60, 128, 41, 51, 61, 128],
        ] {
            raw.push(0); // filter type 0
            raw.extend_from_slice(&row);
        }
        // zlib：CMF=0x78 FLG=0x01（stored）
        let mut z = vec![0x78u8, 0x01];
        z.push(0x01); // final + stored
        z.extend_from_slice(&(raw.len() as u16).to_le_bytes());
        z.extend_from_slice(&(!(raw.len() as u16)).to_le_bytes());
        z.extend_from_slice(&raw);
        z.extend_from_slice(&0u32.to_be_bytes()); // adler32（不校验）

        let mut png = PNG_SIGNATURE.to_vec();
        let ihdr = {
            let mut v = Vec::new();
            v.extend_from_slice(&2u32.to_be_bytes()); // width
            v.extend_from_slice(&2u32.to_be_bytes()); // height
            v.extend_from_slice(&[8, 6, 0, 0, 0]); // depth, color, compression, filter, interlace
            v
        };
        push_chunk(&mut png, b"IHDR", &ihdr);
        push_chunk(&mut png, b"IDAT", &z);
        push_chunk(&mut png, b"IEND", &[]);
        png
    }

    fn push_chunk(out: &mut Vec<u8>, kind: &[u8; 4], body: &[u8]) {
        out.extend_from_slice(&(body.len() as u32).to_be_bytes());
        out.extend_from_slice(kind);
        out.extend_from_slice(body);
        out.extend_from_slice(&[0u8; 4]); // CRC（不计算）
    }

    #[test]
    fn decodes_a_tiny_rgba_png() {
        let img = decode_png(&tiny_png()).unwrap();
        assert_eq!(img.width, 2);
        assert_eq!(img.height, 2);
        assert_eq!(img.pixels.len(), 2 * 2 * 4);
        assert_eq!(&img.pixels[0..4], &[10, 20, 30, 255]);
        assert_eq!(&img.pixels[4..8], &[11, 21, 31, 255]);
        assert_eq!(&img.pixels[8..12], &[40, 50, 60, 128]);
        assert_eq!(&img.pixels[12..16], &[41, 51, 61, 128]);
    }

    #[test]
    fn rejects_non_png() {
        assert!(decode_png(b"not a png at all").is_err());
        assert!(decode_png(&[]).is_err());
    }

    #[test]
    fn rejects_unsupported_deflate_block() {
        let mut z = vec![0x78u8, 0x01];
        z.push(0x02); // final + fixed Huffman
        z.extend_from_slice(&[0u8; 4]); // 占位（adler32）—— 只需让长度检查通过
        let mut png = PNG_SIGNATURE.to_vec();
        let mut ihdr = Vec::new();
        ihdr.extend_from_slice(&1u32.to_be_bytes());
        ihdr.extend_from_slice(&1u32.to_be_bytes());
        ihdr.extend_from_slice(&[8, 6, 0, 0, 0]);
        push_chunk(&mut png, b"IHDR", &ihdr);
        push_chunk(&mut png, b"IDAT", &z);
        let err = decode_png(&png).unwrap_err();
        assert!(err.message.contains("stored"), "{err}");
    }
}
