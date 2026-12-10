//! A fixed application profile of ANSSI MLA v2. Native keys and archives use the
//! upstream encoders. File & pipe descriptors are duplicated by the JNI layer.
use base64::{engine::general_purpose::STANDARD, Engine};
use ed25519_dalek::{Signature as EdSignature, Verifier, VerifyingKey as EdKey};
use ml_dsa::{EncodedSignature, EncodedVerifyingKey, MlDsa87, Signature, VerifyingKey};
use mla::{
    config::{ArchiveReaderConfig, ArchiveWriterConfig},
    crypto::mlakey::{generate_mla_keypair, MLAPrivateKey, MLAPublicKey},
    entry::EntryName,
    ArchiveReader, ArchiveWriter,
};
use sha2::{Digest, Sha256, Sha512};
use std::{
    cell::Cell,
    fs::File,
    io::{self, BufReader, BufWriter, Read, Seek, SeekFrom, Write},
};
use zeroize::Zeroizing;

pub type Result<T> = io::Result<T>;
pub type Report<'a> = dyn Fn(i64, i64) -> Result<()> + 'a;
pub const KEY_LIMIT: usize = 128;
pub const KEY_BYTES: usize = 16_384;
const CHUNK: usize = 256 * 1024;
const MAX_ARCHIVE: u64 = (1_u64 << 40) + (512 << 20);
const ENTRY: &str = "stillseal.payload";
const INVALID: &str = "The archive is damaged or uses an unsupported format.";
const AUTH: &str = "Archive authentication failed. Check the recipient and sender keys.";
const SIGNATURE: &str = "The archive has no matching valid trusted sender signature.";

fn err(message: &'static str) -> io::Error {
    io::Error::other(message)
}
fn mla<T, E>(result: std::result::Result<T, E>) -> Result<T> {
    result.map_err(|_| err(AUTH))
}

pub fn make_keys() -> Result<(Vec<u8>, Zeroizing<Vec<u8>>)> {
    let (private, public) = mla(generate_mla_keypair())?;
    let mut private_bytes = Zeroizing::new(Vec::new());
    mla(private.serialize_private_key(&mut *private_bytes))?;
    Ok((serialize(&public)?, private_bytes))
}

fn serialize(public: &MLAPublicKey) -> Result<Vec<u8>> {
    let mut out = Vec::new();
    mla(public.serialize_public_key(&mut out))?;
    Ok(out)
}

fn public_of(private: MLAPrivateKey) -> MLAPublicKey {
    let (enc, sign) = private.get_private_keys();
    MLAPublicKey::from_encryption_and_signature_verification_keys(
        enc.to_encryption_public_key(),
        sign.to_signature_verification_public_key(),
    )
}

pub fn derive_public(private: &[u8]) -> Result<Vec<u8>> {
    serialize(&public_of(mla(MLAPrivateKey::deserialize_private_key(
        private,
    ))?))
}

fn key_field(canonical: &[u8], line: usize, tag: &[u8], size: usize) -> Result<Vec<u8>> {
    let encoded = canonical
        .split(|b| *b == b'\n')
        .nth(line)
        .and_then(|s| s.strip_suffix(b"\r"))
        .and_then(|s| s.rsplit(|b| *b == b' ').next())
        .ok_or_else(|| err("Invalid public key."))?;
    let data = STANDARD
        .decode(encoded)
        .map_err(|_| err("Invalid public key."))?;
    let raw = data
        .strip_prefix(tag)
        .filter(|raw| raw.len() == size)
        .ok_or_else(|| err("Invalid public key."))?;
    Ok(raw.to_vec())
}

pub fn public_bytes(input: &[u8]) -> Result<Vec<u8>> {
    let canonical = serialize(&mla(MLAPublicKey::deserialize_public_key(input))?)?;
    let supplied = std::str::from_utf8(input)
        .map_err(|_| err("Invalid public key encoding."))?
        .replace("__", "\n")
        .replace("\r\n", "\n")
        .replace('\r', "\n");
    let expected = std::str::from_utf8(&canonical)
        .map_err(|_| err("Invalid public key encoding."))?
        .replace("\r\n", "\n");
    if supplied.strip_suffix('\n').unwrap_or(&supplied) != expected.trim_end_matches('\n') {
        return Err(err("Unsupported public key fields."));
    }
    let encryption = key_field(&canonical, 1, b"mla-kem-public-x25519-mlkem1024\0", 1600)?;
    let x_key = x25519_dalek::PublicKey::from(<[u8; 32]>::try_from(&encryption[..32]).unwrap());
    let test_scalar = x25519_dalek::StaticSecret::from([0x29; 32]);
    if !test_scalar.diffie_hellman(&x_key).was_contributory() {
        return Err(err("Invalid X25519 public key."));
    }
    for p in encryption[32..32 + 1536].chunks_exact(3) {
        if (u16::from(p[0]) | (u16::from(p[1] & 15) << 8)) >= 3329
            || ((u16::from(p[1]) >> 4) | (u16::from(p[2]) << 4)) >= 3329
        {
            return Err(err("Invalid ML-KEM-1024 public key encoding."));
        }
    }
    Ok(canonical)
}

fn expect<R: Read>(src: &mut R, data: &[u8]) -> Result<()> {
    let mut got = vec![0; data.len()];
    src.read_exact(&mut got)?;
    if got != data {
        return Err(err(INVALID));
    }
    Ok(())
}

fn u64le(src: &mut File) -> Result<u64> {
    let mut b = [0; 8];
    src.read_exact(&mut b)?;
    Ok(u64::from_le_bytes(b))
}

// Only this version's fixed options, one optional signer and bounded
// encapsulations are accepted before passing archive input to the MLA parser.
fn header(src: &mut File) -> Result<bool> {
    src.rewind()?;
    expect(src, b"MLAFAAAA\x02\0\0\0\0")?;
    let mut layer = [0; 8];
    src.read_exact(&mut layer)?;
    let signed = &layer == b"SIGMLAAA";
    if signed {
        expect(src, b"\0ENCMLAAA")?;
    } else if &layer != b"ENCMLAAA" {
        return Err(err("Only encrypted MLA v2 archives are accepted."));
    }
    expect(src, &[0; 3])?;
    let count = u64le(src)?;
    if count == 0 || count > KEY_LIMIT as u64 {
        return Err(err("Unsupported recipient count."));
    }
    let len = src.metadata()?.len();
    if len > MAX_ARCHIVE || len < count * 1648 + 128 {
        return Err(err(INVALID));
    }
    src.seek(SeekFrom::End(-17))?;
    expect(src, b"\0\x01\0\0\0\0\0\0\0EMLAAAAA")?;
    src.rewind()?;
    Ok(signed)
}

const TAIL_OPTS: &[u8; 9] = b"\0\x01\0\0\0\0\0\0\0";
const SIG_LEN: u64 = 2 + 64 + 2 + 4627;

fn verify_sender(
    src: &mut File,
    trusted: &[Vec<u8>],
    report: &Report,
    offset: i64,
) -> Result<usize> {
    if trusted.is_empty() {
        return Err(err("Import the sender’s verified public key first."));
    }
    let size = src.metadata()?.len();
    let covered = size
        .checked_sub(9 + 8 + SIG_LEN + 8 + 17)
        .ok_or_else(|| err(INVALID))?;
    src.rewind()?;
    let mut left = covered;
    let mut digest = Sha512::new();
    let mut buffer = vec![0; CHUNK];
    while left > 0 {
        let n = left.min(CHUNK as u64) as usize;
        src.read_exact(&mut buffer[..n])?;
        digest.update(&buffer[..n]);
        left -= n as u64;
        if offset >= 0 {
            report(offset + (covered - left) as i64, offset + covered as i64)?;
        } else {
            report(-1, -1)?;
        }
    }
    expect(src, TAIL_OPTS)?;
    if u64le(src)? != SIG_LEN {
        return Err(err(SIGNATURE));
    }
    expect(src, &[0, 0])?;
    let mut ed = [0u8; 64];
    src.read_exact(&mut ed)?;
    expect(src, &[1, 0])?;
    let mut pq = EncodedSignature::<MlDsa87>::default();
    src.read_exact(&mut pq)?;
    if u64le(src)? != SIG_LEN + 8 {
        return Err(err(SIGNATURE));
    }
    expect(src, TAIL_OPTS)?;
    expect(src, b"EMLAAAAA")?;
    let ed = EdSignature::from_bytes(&ed);
    let pq = Signature::<MlDsa87>::decode(&pq).ok_or_else(|| err(SIGNATURE))?;
    let hash = digest.finalize();
    let mut matched = None;
    for (i, pub_bytes) in trusted.iter().enumerate() {
        let public = public_bytes(pub_bytes)?;
        let key = key_field(
            &public,
            2,
            b"mla-signature-verification-public-ed25519-mldsa87\0",
            2624,
        )?;
        let ed_key =
            EdKey::from_bytes(key[..32].try_into().unwrap()).map_err(|_| err(SIGNATURE))?;
        if ed_key.verify(&hash, &ed).is_err() {
            continue;
        }
        let raw =
            EncodedVerifyingKey::<MlDsa87>::try_from(&key[32..]).map_err(|_| err(SIGNATURE))?;
        let pq_key = VerifyingKey::<MlDsa87>::decode(&raw);
        if pq_key.verify_with_context(&hash, b"MLAMLDSA87SigMethod", &pq) {
            if matched.replace(i).is_some() {
                return Err(err("More than one contact has the same signing key."));
            }
        }
    }
    src.rewind()?;
    matched.ok_or_else(|| err(SIGNATURE))
}

struct CompleteWriter(BufWriter<File>);
impl Write for CompleteWriter {
    fn write(&mut self, b: &[u8]) -> Result<usize> {
        self.0.write_all(b)?;
        Ok(b.len())
    }
    fn flush(&mut self) -> Result<()> {
        self.0.flush()
    }
}

#[cfg(unix)]
use std::os::fd::AsRawFd;

#[cfg(unix)]
fn poll_io(fd: &File, events: i16, report: &Report) -> Result<()> {
    let mut p = libc::pollfd {
        fd: fd.as_raw_fd(),
        events,
        revents: 0,
    };
    loop {
        report(-1, -1)?;
        // A timeout allows Java cancellation while a pipe peer is paused.
        let n = unsafe { libc::poll(&mut p, 1, 100) };
        if n > 0 {
            return Ok(());
        }
        if n < 0 {
            let e = io::Error::last_os_error();
            if e.kind() != io::ErrorKind::Interrupted {
                return Err(e);
            }
        }
    }
}

pub fn encrypt_from_reader<R: Read>(
    mut payload: R,
    mut dest: File,
    recipients: Vec<Vec<u8>>,
    signing: Option<Zeroizing<Vec<u8>>>,
    report: &Report,
) -> Result<()> {
    let expected = -1i64;
    let meta = dest.metadata()?;
    if !meta.is_file() || meta.len() != 0 || expected < -1 || expected > MAX_ARCHIVE as i64 {
        return Err(err("Choose a new, empty private archive destination."));
    }
    dest.rewind()?;
    if recipients.is_empty() {
        return Err(err("Choose at least one recipient."));
    }
    let mut keys = Vec::new();
    for raw in recipients {
        let pub_bytes = public_bytes(&raw)?;
        keys.push(
            mla(MLAPublicKey::deserialize_public_key(pub_bytes.as_slice()))?
                .get_public_keys()
                .0,
        );
    }
    let signer = signing.as_ref().map(|s| derive_public(s)).transpose()?;
    let config = if let Some(s) = signing {
        let sk = mla(MLAPrivateKey::deserialize_private_key(s.as_slice()))?
            .get_private_keys()
            .1;
        mla(ArchiveWriterConfig::with_encryption_with_signature(
            &keys,
            &[sk],
        ))?
    } else {
        mla(ArchiveWriterConfig::with_encryption_without_signature(
            &keys,
        ))?
    }
    .without_compression();
    let target = CompleteWriter(BufWriter::with_capacity(CHUNK, dest.try_clone()?));
    let mut archive = mla(ArchiveWriter::from_config(target, config))?;
    let name = EntryName::from_path(ENTRY).map_err(|_| err(INVALID))?;
    let id = mla(archive.start_entry(name))?;
    let mut buffer = Zeroizing::new(vec![0; CHUNK]);
    let mut used = 0i64;
    let goal = if expected < 0 {
        -1
    } else if signer.is_some() {
        expected * 2
    } else {
        expected
    };
    report(0, goal)?;
    loop {
        let n = payload.read(&mut buffer)?;
        if n == 0 {
            break;
        }
        used += n as i64;
        if used > MAX_ARCHIVE as i64 || (expected >= 0 && used > expected) {
            return Err(err("Payload size changed."));
        }
        mla(archive.append_entry_content(id, n as u64, &buffer[..n]))?;
        report(used, goal)?;
    }
    if expected >= 0 && used != expected {
        return Err(err("The input payload was interrupted."));
    }
    mla(archive.end_entry(id))?;
    let mut writer = mla(archive.finalize())?;
    writer.flush()?;
    dest.sync_all()?;
    if let Some(key) = signer {
        if !header(&mut dest)? {
            return Err(err(SIGNATURE));
        }
        verify_sender(&mut dest, &[key], report, used)?;
    }
    Ok(())
}

struct Input<'a> {
    file: File,
    report: &'a Report<'a>,
    construction: &'a Cell<bool>,
    budget: u64,
}
impl Read for Input<'_> {
    fn read(&mut self, b: &mut [u8]) -> Result<usize> {
        (self.report)(-1, -1)?;
        let n = self.file.read(b)?;
        if self.construction.get() {
            self.budget = self
                .budget
                .checked_sub(n as u64)
                .ok_or_else(|| err(INVALID))?;
        }
        Ok(n)
    }
}
impl Seek for Input<'_> {
    fn seek(&mut self, p: SeekFrom) -> Result<u64> {
        self.file.seek(p)
    }
}

fn write_chunk(out: &mut File, pipe: bool, buffer: &[u8], report: &Report) -> Result<()> {
    #[cfg(unix)]
    if pipe {
        for chunk in buffer.chunks(4096) {
            poll_io(out, libc::POLLOUT, report)?;
            out.write_all(chunk)?;
        }
        return Ok(());
    }
    let _ = (pipe, report);
    out.write_all(buffer)
}

pub fn decrypt(
    mut src: File,
    mut dest: Option<File>,
    privs: Vec<Zeroizing<Vec<u8>>>,
    trusted: Vec<Vec<u8>>,
    report: &Report,
) -> Result<i32> {
    if !src.metadata()?.is_file() {
        return Err(err("Select a seekable private archive file."));
    }
    if privs.is_empty() {
        return Err(err("Unlock a recipient identity first."));
    }
    let size = src.metadata()?.len();
    let signed = header(&mut src)?;
    let signer = if signed {
        Some(verify_sender(&mut src, &trusted, report, -1)?)
    } else {
        None
    };
    let incoming = if let Some(i) = signer {
        let pubkey = mla(MLAPublicKey::deserialize_public_key(trusted[i].as_slice()))?
            .get_public_keys()
            .1;
        ArchiveReaderConfig::with_signature_verification(&[pubkey])
    } else {
        ArchiveReaderConfig::without_signature_verification()
    };
    let mut dec_keys = Vec::new();
    for raw in privs {
        dec_keys.push(
            mla(MLAPrivateKey::deserialize_private_key(raw.as_slice()))?
                .get_private_keys()
                .0,
        );
    }
    let constructing = Cell::new(true);
    let input = Input {
        file: src,
        report,
        construction: &constructing,
        budget: (if signed { size } else { 0 }) + (16 << 20),
    };
    let (mut archive, valid) = mla(ArchiveReader::from_config(
        BufReader::with_capacity(CHUNK, input),
        incoming.with_encryption(&dec_keys),
    ))?;
    constructing.set(false);
    if valid.len() != usize::from(signed) {
        return Err(err(SIGNATURE));
    }
    let name = EntryName::from_path(ENTRY).map_err(|_| err(INVALID))?;
    {
        let mut names = mla(archive.list_entries())?;
        if names.next() != Some(&name) || names.next().is_some() {
            return Err(err("This is not a Stillseal archive."));
        }
    }
    let expected_footer = mla(archive.get_hash(&name))?.ok_or_else(|| err(INVALID))?;
    let mut buffer = Zeroizing::new(vec![0; CHUNK]);
    let mut prior = None;
    let passes = if dest.is_some() { 2 } else { 1 };
    for pass in 0..passes {
        let mut entry = mla(archive.get_entry(name.clone()))?.ok_or_else(|| err(INVALID))?;
        let total = entry.get_size();
        if total > size || total > MAX_ARCHIVE {
            return Err(err("The declared payload exceeds the archive size."));
        }
        let mut read = 0u64;
        let mut hash = Sha256::new();
        let pipe = dest
            .as_ref()
            .map(|f| f.metadata().map(|m| !m.is_file()))
            .transpose()?
            .unwrap_or(false);
        if pass == 1 && !pipe {
            let out = dest.as_mut().unwrap();
            if out.metadata()?.len() != 0 {
                return Err(err("The output must be new and empty."));
            }
            out.rewind()?;
        }
        loop {
            let n = entry.data.read(&mut buffer)?;
            if n == 0 {
                break;
            }
            read += n as u64;
            if read > total {
                return Err(err(INVALID));
            }
            hash.update(&buffer[..n]);
            if pass == 1 {
                let out = dest.as_mut().unwrap();
                write_chunk(out, pipe, &buffer[..n], report)?;
            }
            report(
                (pass as u64 * total + read) as i64,
                (total * passes as u64) as i64,
            )?;
        }
        let digest = hash.finalize();
        if read != total
            || digest[..] != expected_footer[..]
            || prior.as_ref().is_some_and(|p| p != &digest)
        {
            return Err(err(AUTH));
        }
        prior = Some(digest);
    }
    if let Some(mut f) = dest {
        f.flush()?;
        if f.metadata()?.is_file() {
            f.sync_all()?;
        }
    }
    Ok(signer.map_or(-1, |i| i as i32))
}
