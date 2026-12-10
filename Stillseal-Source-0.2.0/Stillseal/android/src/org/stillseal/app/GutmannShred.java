package org.stillseal.app;

import java.io.IOException;
import java.nio.ByteBuffer;
import java.nio.channels.FileChannel;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.security.MessageDigest;
import java.security.SecureRandom;
import java.util.ArrayList;
import java.util.Collections;
import java.util.List;
import java.util.concurrent.atomic.AtomicBoolean;

/** Gutmann 35-pass overwrite of one regular file. Host-testable without Android APIs. */
final class GutmannShred {
  static final int PASSES = 35;
  static final int CHUNK = 256 * 1024;
  static final String PARTIAL =
      "The original file may be partially overwritten. The encrypted archive was kept. "
          + "The original should not be treated as intact.";
  static final byte[][] GUTMANN_FIXED = {
      {0x55}, {(byte) 0xAA},
      {(byte) 0x92, 0x49, 0x24}, {0x49, 0x24, (byte) 0x92}, {0x24, (byte) 0x92, 0x49},
      {0x00}, {0x11}, {0x22}, {0x33}, {0x44}, {0x55}, {0x66}, {0x77},
      {(byte) 0x88}, {(byte) 0x99}, {(byte) 0xAA}, {(byte) 0xBB}, {(byte) 0xCC}, {(byte) 0xDD},
      {(byte) 0xEE}, {(byte) 0xFF},
      {(byte) 0x92, 0x49, 0x24}, {0x49, 0x24, (byte) 0x92}, {0x24, (byte) 0x92, 0x49},
      {0x6D, (byte) 0xB6, (byte) 0xDB}, {(byte) 0xB6, (byte) 0xDB, 0x6D}, {(byte) 0xDB, 0x6D, (byte) 0xB6},
  };

  interface Progress {
    void pass(int done, int total);
  }

  interface Sink {
    void seek(long position) throws IOException;
    void write(byte[] data, int offset, int length) throws IOException;
    void sync() throws IOException;
  }

  static final class FileId {
    final String path;
    final long dev;
    final long ino;
    final long size;
    final long nlink;
    final byte[] digest;

    FileId(String path, long dev, long ino, long size, long nlink) {
      this(path, dev, ino, size, nlink, null);
    }

    FileId(String path, long dev, long ino, long size, long nlink, byte[] digest) {
      this.path = path;
      this.dev = dev;
      this.ino = ino;
      this.size = size;
      this.nlink = nlink;
      this.digest = digest;
    }

    boolean same(FileId other) {
      if (other == null || dev != other.dev || ino != other.ino || size != other.size) return false;
      if (digest == null || other.digest == null) return digest == other.digest;
      return MessageDigest.isEqual(digest, other.digest);
    }
  }

  static final class Skip extends IOException {
    Skip(String message) { super(message); }
  }

  static final class Interrupted extends IOException {
    Interrupted() { super(PARTIAL); }
    Interrupted(String message) { super(message); }
  }

  private GutmannShred() {}

  static String confirmText(String source, String destination, boolean flashWarning) {
    String text = "Source:\n" + source + "\n\nEncrypted archive:\n" + destination
        + "\n\nOverwriting is irreversible. Backups and snapshots may retain copies.";
    if (flashWarning) {
      text += "\n\nOn flash storage and SSDs, copies may remain after overwrite.";
    }
    return text;
  }

  static byte[][] passes() {
    List<byte[]> fixed = new ArrayList<>();
    Collections.addAll(fixed, GUTMANN_FIXED);
    Collections.shuffle(fixed, new SecureRandom());
    byte[][] out = new byte[PASSES][];
    for (int i = 0; i < 4; i++) out[i] = null;
    for (int i = 0; i < 27; i++) out[4 + i] = fixed.get(i);
    for (int i = 31; i < PASSES; i++) out[i] = null;
    return out;
  }

  static byte[] repeat(byte[] pattern, int length) {
    if (pattern.length == 1) {
      byte[] block = new byte[length];
      for (int i = 0; i < length; i++) block[i] = pattern[0];
      return block;
    }
    byte[] block = new byte[length];
    int filled = 0;
    while (filled < length) {
      int n = Math.min(pattern.length, length - filled);
      System.arraycopy(pattern, 0, block, filled, n);
      filled += n;
    }
    return block;
  }

  static void overwrite(Path path, FileId identity, AtomicBoolean cancel, Progress progress)
      throws IOException {
    Path target = path.toAbsolutePath().normalize();
    if (identity != null && !target.toString().equals(Path.of(identity.path).toAbsolutePath().normalize().toString())
        && !target.toString().equalsIgnoreCase(Path.of(identity.path).toAbsolutePath().normalize().toString())) {
      throw new Skip("The original file changed or was replaced. It was not overwritten.");
    }
    if (!Files.isRegularFile(target) || Files.isSymbolicLink(target)) {
      throw new Skip("Shredding applies to individual files only. The original was kept.");
    }
    long size = Files.size(target);
    if (identity != null && size != identity.size) {
      throw new Skip("The original file changed or was replaced. It was not overwritten.");
    }
    try (FileChannel channel = FileChannel.open(target, StandardOpenOption.WRITE, StandardOpenOption.READ)) {
      byte[] live = digest(channel, size);
      channel.position(0);
      if (identity != null && identity.digest != null && !MessageDigest.isEqual(identity.digest, live)) {
        throw new Skip("The original file changed or was replaced. It was not overwritten.");
      }
      overwrite(new ChannelSink(channel), size, cancel, progress);
    } catch (Skip | Interrupted error) {
      throw error;
    } catch (IOException error) {
      throw error;
    }
    try {
      Files.delete(target);
    } catch (IOException error) {
      throw new Interrupted();
    }
  }

  static void overwrite(Sink sink, long size, AtomicBoolean cancel, Progress progress) throws IOException {
    SecureRandom random = new SecureRandom();
    boolean started = false;
    byte[][] sequence = passes();
    try {
      for (int index = 0; index < sequence.length; index++) {
        if (cancel != null && cancel.get()) {
          if (started) throw new Interrupted();
          throw new IOException("Operation canceled.");
        }
        sink.seek(0);
        long remaining = size;
        byte[] pattern = sequence[index];
        while (remaining > 0) {
          if (cancel != null && cancel.get()) throw new Interrupted();
          int length = (int) Math.min(remaining, CHUNK);
          byte[] block = pattern == null ? randomBytes(random, length) : repeat(pattern, length);
          sink.write(block, 0, block.length);
          remaining -= block.length;
          started = true;
        }
        if (size == 0) started = true;
        sink.sync();
        if (progress != null) progress.pass(index + 1, PASSES);
      }
      if (cancel != null && cancel.get()) throw new Interrupted();
    } catch (Skip | Interrupted error) {
      throw error;
    } catch (IOException error) {
      if (started) {
        Interrupted wrapped = new Interrupted();
        wrapped.initCause(error);
        throw wrapped;
      }
      Skip skip = new Skip("StillSeal could not overwrite the original file. It was not shredded.");
      skip.initCause(error);
      throw skip;
    }
  }

  static byte[] digest(FileChannel channel, long size) throws IOException {
    try {
      MessageDigest sha = MessageDigest.getInstance("SHA-256");
      channel.position(0);
      ByteBuffer buf = ByteBuffer.allocate(CHUNK);
      long remaining = size;
      while (remaining > 0) {
        buf.clear();
        if (remaining < buf.capacity()) buf.limit((int) remaining);
        int n = channel.read(buf);
        if (n <= 0) throw new Skip("The original file changed or was replaced. It was not overwritten.");
        sha.update(buf.array(), 0, n);
        remaining -= n;
      }
      return sha.digest();
    } catch (java.security.NoSuchAlgorithmException error) {
      throw new IOException("StillSeal could not bind to the original file. It was not overwritten.", error);
    }
  }

  static byte[] digestBytes(byte[] data) throws IOException {
    try {
      return MessageDigest.getInstance("SHA-256").digest(data);
    } catch (java.security.NoSuchAlgorithmException error) {
      throw new IOException("StillSeal could not bind to the original file. It was not overwritten.", error);
    }
  }

  private static byte[] randomBytes(SecureRandom random, int length) {
    byte[] block = new byte[length];
    random.nextBytes(block);
    return block;
  }

  private static final class ChannelSink implements Sink {
    private final FileChannel channel;

    ChannelSink(FileChannel channel) { this.channel = channel; }

    public void seek(long position) throws IOException { channel.position(position); }

    public void write(byte[] data, int offset, int length) throws IOException {
      int wrote = channel.write(ByteBuffer.wrap(data, offset, length));
      if (wrote <= 0) throw new Interrupted();
    }

    public void sync() throws IOException { channel.force(true); }
  }
}
