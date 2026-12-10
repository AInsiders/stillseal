//! Offline wrapper for the fixed profile recovered from Stillseal Android.
//! Key data is length-bounded base64 over stdin, never command-line arguments.
mod codec;

use base64::{engine::general_purpose::STANDARD, Engine};
use std::{env, fs::{File, OpenOptions}, io::{self, BufRead, Write}};
use zeroize::Zeroizing;

fn invalid() -> io::Error {
    io::Error::other("Invalid encryption engine request.")
}

fn key(line: &str) -> io::Result<Vec<u8>> {
    let value = STANDARD.decode(line).map_err(|_| invalid())?;
    if value.is_empty() || value.len() > codec::KEY_BYTES {
        return Err(invalid());
    }
    Ok(value)
}

fn list(line: &str) -> io::Result<Vec<Vec<u8>>> {
    let keys: Vec<Vec<u8>> = if line.is_empty() {
        Vec::new()
    } else {
        line.split(',').map(key).collect::<io::Result<_>>()?
    };
    if keys.len() > codec::KEY_LIMIT {
        return Err(invalid());
    }
    Ok(keys)
}

fn command() -> io::Result<()> {
    let args: Vec<_> = env::args_os().skip(1).collect();
    let [operation, paths @ ..] = args.as_slice() else { return Err(invalid()); };
    let operation = operation.to_str().ok_or_else(invalid)?;
    let stdin = io::stdin();
    let mut input = stdin.lock();
    let mut metadata = Zeroizing::new(String::new());
    if operation != "generate" {
        use std::io::Read;
        input.by_ref().take(7 * 1024 * 1024).read_line(&mut metadata)?;
        if !metadata.ends_with('\n') { return Err(invalid()); }
        metadata.pop();
    }
    let mut pieces = metadata.split('|');
    let first = pieces.next().unwrap_or("");
    let second = pieces.next().unwrap_or("");
    if pieces.next().is_some() { return Err(invalid()); }
    let report = |done: i64, total: i64| -> io::Result<()> {
        if done >= 0 && (total > 0 || done == 0) {
            writeln!(io::stdout(), "progress\t{done}\t{total}")?;
        }
        Ok(())
    };
    match (operation, paths) {
        ("generate", []) => {
            let (public, private) = codec::make_keys()?;
            println!("{}", STANDARD.encode(public));
            println!("{}", Zeroizing::new(STANDARD.encode(private.as_slice())).as_str());
        }
        ("derive", []) => {
            let bytes = Zeroizing::new(key(first)?);
            println!("{}", STANDARD.encode(codec::derive_public(&bytes)?));
        }
        ("validate", []) => {
            println!("{}", STANDARD.encode(codec::public_bytes(&key(first)?)?));
        }
        ("encrypt", [dest]) => {
            let keys = list(first)?;
            let signing = if second.is_empty() { None } else { Some(Zeroizing::new(key(second)?)) };
            let dest = OpenOptions::new().read(true).write(true).create_new(true).open(dest)?;
            codec::encrypt_from_reader(input, dest, keys, signing, &report)?;
        }
        ("decrypt", [source, dest]) => {
            let keys = list(first)?.into_iter().map(Zeroizing::new).collect();
            let trusted = list(second)?;
            let out = OpenOptions::new().write(true).create_new(true).open(dest)?;
            let signer = codec::decrypt(File::open(source)?, Some(out), keys, trusted, &report)?;
            println!("signer\t{signer}");
        }
        ("verify", [source]) => {
            let keys = list(first)?.into_iter().map(Zeroizing::new).collect();
            let trusted = list(second)?;
            let signer = codec::decrypt(File::open(source)?, None, keys, trusted, &report)?;
            println!("signer\t{signer}");
        }
        _ => return Err(invalid()),
    }
    Ok(())
}

fn main() {
    if let Err(error) = command() {
        eprintln!("{error}");
        std::process::exit(1);
    }
}
