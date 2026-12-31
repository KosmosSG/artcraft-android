use std::{env, fs, hint::black_box, time::Instant};

fn main() {
    let args: Vec<_> = env::args().collect();
    let input = fs::read(&args[1]).expect("read shared DOCX");
    let mut output = Vec::new();
    for cycle in 0..6 {
        let start = Instant::now();
        let doc = wordcraft_docx::read(black_box(&input)).expect("open DOCX");
        let opened = start.elapsed();
        let save = Instant::now();
        output = wordcraft_docx::write(black_box(&doc)).expect("save DOCX");
        let saved = save.elapsed();
        drop(doc);
        let status = fs::read_to_string("/proc/self/status").expect("Linux RSS counters");
        let kib = |field: &str| -> u64 {
            status.lines().find_map(|line| line.strip_prefix(field))
                .and_then(|value| value.split_whitespace().next())
                .and_then(|value| value.parse().ok()).expect("RSS counter in KiB")
        };
        println!("{cycle},{},{},{},{}", opened.as_micros(), saved.as_micros(),
                 kib("VmRSS:"), kib("VmHWM:"));
    }
    fs::write(&args[2], output).expect("write round trip");
}
