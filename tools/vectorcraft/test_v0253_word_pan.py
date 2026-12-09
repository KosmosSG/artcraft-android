"""Compile the actual staged in-place raster function, without a Cargo dependency build."""
from pathlib import Path
import subprocess
import sys
import tempfile

root = Path(sys.argv[1])
raster = (root / "source/vectorcraft/crates/ui-egui/src/canvas/raster.rs").read_text()
start = raster.index("fn moved_pixels_in_place(")
end = raster.index("\n#[cfg(test)]\nmod android14_inplace_pan_tests", start)
function = raster[start:end].strip()
assert "Vec<u32>" in function and "Option<Vec<u32>>" in function
assert "pub(crate) pixels: Option<Vec<u32>>," in raster
assert "let shifted = moved_pixels_in_place(k.pixels.take()?, job.w, job.h, pan)?;" in raster
assert "pixels: holds_pixels.then(|| img.pixels.clone())," in raster
assert "moved_pixels(bytemuck::cast_slice(k.pixels.as_ref()?), job.w, job.h, pan)" in raster
vendor = (root / "vendor/egui-winit/src/lib.rs").read_text()
assert vendor.count("tool_window: _, // Windows-only viewport hint; Android ignores it.") == 1

tests = r'''
#[test]
fn reference_pixel_words_and_allocation_identity() {
    let mut count = 0;
    for w in 1u32..=13 {
        for h in 1u32..=9 {
            let src: Vec<u32> = (0..w*h).map(|i| i.wrapping_mul(0x9e3779b9).wrapping_add(0x12345678)).collect();
            for dy in -(i64::from(h)+2)..=(i64::from(h)+2) {
                for dx in -(i64::from(w)+2)..=(i64::from(w)+2) {
                    let mut expected = vec![0u32; src.len()];
                    for y in 0..i64::from(h) {
                        for x in 0..i64::from(w) {
                            let (sx, sy) = (x-dx, y-dy);
                            if sx >= 0 && sy >= 0 && sx < i64::from(w) && sy < i64::from(h) {
                                expected[(y*i64::from(w)+x) as usize] = src[(sy*i64::from(w)+sx) as usize];
                            }
                        }
                    }
                    let input = src.clone();
                    let ptr = input.as_ptr();
                    let output = moved_pixels_in_place(input,w,h,(dx,dy)).unwrap();
                    assert_eq!(output, expected, "{w}x{h} offset {dx},{dy}");
                    assert_eq!(ptr, output.as_ptr());
                    count += 1;
                }
            }
        }
    }
    println!("Validated {count} raster shifts with allocation identity");
}
#[test]
fn invalid_and_extreme_frames() {
    assert!(moved_pixels_in_place(vec![], 0, 1, (0,0)).is_none());
    assert!(moved_pixels_in_place(vec![1], 2, 2, (0,0)).is_none());
    for offset in [(i64::MIN,0),(i64::MAX,0),(0,i64::MIN),(0,i64::MAX)] {
        let input = vec![u32::MAX;4];
        let ptr = input.as_ptr();
        let output = moved_pixels_in_place(input,2,2,offset).unwrap();
        assert_eq!(output, vec![0;4]);
        assert_eq!(output.as_ptr(), ptr);
    }
}
'''
with tempfile.TemporaryDirectory() as tmp:
    source = Path(tmp) / "word_pan.rs"
    exe = Path(tmp) / "word_pan_tests"
    source.write_text(function + "\n" + tests)
    subprocess.run(["rustc", "--edition=2024", "--test", str(source), "-o", str(exe)], check=True)
    subprocess.run([str(exe), "--nocapture"], check=True)
print("PASS: staged word-pan function, allocation reuse, invalid-frame fallback and viewport field")
