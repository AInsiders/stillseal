package org.stillseal.app;

import android.app.AlertDialog;
import android.content.Context;
import android.net.Uri;
import android.os.Environment;
import android.os.ParcelFileDescriptor;
import android.provider.DocumentsContract;
import android.system.ErrnoException;
import android.system.Os;
import android.system.OsConstants;
import android.system.StructStat;
import java.io.File;
import java.io.FileDescriptor;
import java.io.IOException;
import java.io.OutputStream;
import java.security.MessageDigest;
import java.util.IdentityHashMap;
import java.util.Map;
import java.util.concurrent.atomic.AtomicBoolean;
import org.json.JSONArray;
import org.json.JSONObject;
import org.stillseal.app.AppBridge.Job;

/** Optional Gutmann shred after a single-file Android encrypt job. */
final class ShredAfterEncrypt {
  private static final Map<Job, GutmannShred.FileId> CAPTURED = new IdentityHashMap<>();
  private static final Map<Job, String> CAPTURE_REASON = new IdentityHashMap<>();

  private ShredAfterEncrypt() {}

  static boolean wants(Job job) {
    if (job == null || job.data == null) return false;
    return job.data.optBoolean("shredOriginal") && "file".equals(job.data.optString("mode"));
  }

  /** @return true when a confirmation dialog will call execute or cancel. */
  static boolean confirmThenExecute(AppBridge bridge, Job job) {
    if (!wants(job)) return false;
    MainActivity host = bridge.host();
    capture(host, job);
    String source = label(host, job.input);
    String destination = label(host, job.tree);
    if (job.name != null && !job.name.isEmpty()) {
      destination = destination.isEmpty() ? job.name : destination + "/" + job.name;
    }
    String message = GutmannShred.confirmText(source, destination, true);
    host.runOnUiThread(() -> ThemeChrome.styleDialog(host, new AlertDialog.Builder(host)
        .setTitle("Shred original after encryption?")
        .setMessage("Overwrite the original file after the archive is saved and verified?\n\n" + message)
        .setPositiveButton("Overwrite original", (dialog, which) -> bridge.runJob(job))
        .setNegativeButton("Keep original", (dialog, which) -> cancel(bridge, job))
        .setOnCancelListener(dialog -> cancel(bridge, job))
        .show()));
    return true;
  }

  static Object afterEncrypt(AppBridge bridge, Job job, Object result) {
    if (!(result instanceof JSONObject) || !wants(job)) {
      forget(job);
      return result;
    }
    JSONObject out = (JSONObject) result;
    try {
      shred(bridge, job, out);
    } catch (GutmannShred.Interrupted error) {
      put(out, "shredWarning", error.getMessage());
    } catch (Exception error) {
      if ("Operation canceled.".equals(message(error))) {
        put(out, "shredSkipped", "Shredding was canceled. The original file was kept.");
      } else {
        put(out, "shredWarning", GutmannShred.PARTIAL);
      }
    } finally {
      forget(job);
    }
    return out;
  }

  private static void shred(AppBridge bridge, Job job, JSONObject result) throws Exception {
    result.put("shredded", false);
    String reason = CAPTURE_REASON.remove(job);
    GutmannShred.FileId identity = CAPTURED.remove(job);
    if (reason != null) {
      result.put("shredSkipped", reason);
      return;
    }
    if (identity == null) {
      result.put("shredSkipped", "StillSeal could not bind to the original file. It was not overwritten.");
      return;
    }
    Vault vault = bridge.vault();
    byte[][] privateKeys = localRecipient(vault, job.data.optJSONArray("recipientIds"));
    if (privateKeys == null || privateKeys.length == 0) {
      result.put("shredSkipped",
          "No selected recipient can be verified from this unlocked vault. The original file was kept.");
      return;
    }
    JobKeepAlive.progress(bridge, job, 0, "Verifying encrypted archive…");
    byte[] payloadDigest;
    try {
      payloadDigest = verify(bridge.host(), job, result, privateKeys, vault.verificationKeys());
    } catch (Exception error) {
      if ("Operation canceled.".equals(message(error))) throw error;
      result.put("shredSkipped",
          "The encrypted archive could not be verified with a local recipient key. The original file was kept.");
      return;
    } finally {
      wipe(privateKeys);
    }
    if (identity.digest == null || payloadDigest == null || !MessageDigest.isEqual(identity.digest, payloadDigest)) {
      result.put("shredSkipped",
          "The encrypted archive does not match the original file. The original file was kept.");
      return;
    }
    File file = new File(identity.path);
    GutmannShred.FileId current;
    try {
      current = capturePath(file);
    } catch (Exception error) {
      result.put("shredSkipped", "The original file changed or was replaced. It was not overwritten.");
      return;
    }
    if (!identity.same(current)) {
      result.put("shredSkipped", "The original file changed or was replaced. It was not overwritten.");
      return;
    }
    try {
      overwrite(bridge.host(), job, identity);
    } catch (GutmannShred.Skip error) {
      result.put("shredSkipped", error.getMessage());
      return;
    }
    result.put("shredded", true);
  }

  private static byte[] verify(Context context, Job job, JSONObject result, byte[][] privateKeys,
      byte[][] trusted) throws Exception {
    Uri dest = Uri.parse(result.optString("path"));
    if (dest == null || dest.getScheme() == null) {
      throw new IOException("The encrypted archive could not be verified with a local recipient key. The original file was kept.");
    }
    File tmp = ArchiveOps.temp(context);
    try {
      AtomicBoolean cancel = job.cancel;
      ArchiveOps.Progress progress = (done, total) ->
          JobKeepAlive.progress(JobKeepAlive.bridge(), job,
              total <= 0 ? 0 : (int) Math.min(99, done * 100 / total),
              "Verifying encrypted archive…");
      ArchiveOps.snapshot(context, "file", "", dest, tmp, cancel, progress);
      HashingReceiver receiver = new HashingReceiver();
      ArchiveOps.read(context, tmp, privateKeys, trusted, receiver, cancel, progress, 0, 1000);
      return receiver.digest();
    } finally {
      ArchiveOps.release(tmp);
    }
  }

  private static void overwrite(Context context, Job job, GutmannShred.FileId identity) throws Exception {
    ParcelFileDescriptor pfd = openWritable(context, job.input, identity);
    boolean started = false;
    try {
      FileDescriptor fd = pfd.getFileDescriptor();
      StructStat st = Os.fstat(fd);
      byte[] live = digestFd(fd, st.st_size);
      GutmannShred.FileId current = new GutmannShred.FileId(
          identity.path, st.st_dev, st.st_ino, st.st_size, st.st_nlink, live);
      if (!identity.same(current)) {
        throw new GutmannShred.Skip("The original file changed or was replaced. It was not overwritten.");
      }
      if (current.nlink > 1) {
        throw new GutmannShred.Skip("The original file has multiple hard links. It was not overwritten.");
      }
      GutmannShred.overwrite(new OsSink(fd), identity.size, job.cancel, (done, total) -> {
        JobKeepAlive.progress(JobKeepAlive.bridge(), job, done * 100 / total,
            "Shredding original… pass " + done + " of " + total);
      });
      started = true;
    } catch (ErrnoException error) {
      if (started) throw new GutmannShred.Interrupted();
      throw new GutmannShred.Skip("StillSeal could not overwrite the original file. It was not shredded.");
    } finally {
      try { pfd.close(); } catch (Exception ignored) {}
    }
    if (!new File(identity.path).delete()) {
      try {
        if (!DocumentsContract.deleteDocument(context.getContentResolver(), job.input)) {
          throw new GutmannShred.Interrupted();
        }
      } catch (Exception failed) {
        throw new GutmannShred.Interrupted();
      }
    }
  }

  private static ParcelFileDescriptor openWritable(Context context, Uri uri, GutmannShred.FileId identity)
      throws Exception {
    try {
      FileDescriptor raw = Os.open(identity.path, OsConstants.O_RDWR | OsConstants.O_NOFOLLOW, 0);
      try {
        return ParcelFileDescriptor.dup(raw);
      } finally {
        try { Os.close(raw); } catch (ErrnoException ignored) {}
      }
    } catch (ErrnoException ignored) {
    }
    ParcelFileDescriptor pfd = FilesAPI.open(context, uri, "rw");
    StructStat st = Os.fstat(pfd.getFileDescriptor());
    byte[] live = digestFd(pfd.getFileDescriptor(), st.st_size);
    if (st.st_dev != identity.dev || st.st_ino != identity.ino || st.st_size != identity.size
        || identity.digest == null || !MessageDigest.isEqual(identity.digest, live)) {
      pfd.close();
      throw new GutmannShred.Skip("The original file changed or was replaced. It was not overwritten.");
    }
    return pfd;
  }

  private static void capture(Context context, Job job) {
    CAPTURED.remove(job);
    CAPTURE_REASON.remove(job);
    try {
      CAPTURED.put(job, captureUri(context, job.input));
    } catch (GutmannShred.Skip error) {
      CAPTURE_REASON.put(job, error.getMessage());
    } catch (Exception error) {
      CAPTURE_REASON.put(job, "StillSeal could not bind to the original file. It was not overwritten.");
    }
  }

  private static GutmannShred.FileId captureUri(Context context, Uri uri) throws Exception {
    FilesAPI.local(context, uri);
    ParcelFileDescriptor pfd = FilesAPI.open(context, uri, "r");
    try {
      StructStat st = Os.fstat(pfd.getFileDescriptor());
      if (!OsConstants.S_ISREG(st.st_mode)) {
        throw new GutmannShred.Skip("Shredding applies to individual files only. The original was kept.");
      }
      if (st.st_nlink > 1) {
        throw new GutmannShred.Skip("The original file has multiple hard links. It was not overwritten.");
      }
      String path = realPath(pfd, uri);
      if (path == null) {
        throw new GutmannShred.Skip(
            "StillSeal could not open a real filesystem path for the original file. It was not overwritten.");
      }
      try {
        StructStat link = Os.lstat(path);
        if (OsConstants.S_ISLNK(link.st_mode)) {
          throw new GutmannShred.Skip("The original uses a symbolic link or reparse point. It was not overwritten.");
        }
      } catch (ErrnoException error) {
        throw new GutmannShred.Skip("StillSeal could not bind to the original file. It was not overwritten.");
      }
      byte[] digest = digestFd(pfd.getFileDescriptor(), st.st_size);
      return new GutmannShred.FileId(path, st.st_dev, st.st_ino, st.st_size, st.st_nlink, digest);
    } finally {
      pfd.close();
    }
  }

  private static GutmannShred.FileId capturePath(File file) throws Exception {
    StructStat st = Os.lstat(file.getAbsolutePath());
    if (!OsConstants.S_ISREG(st.st_mode)) {
      throw new GutmannShred.Skip("Shredding applies to individual files only. The original was kept.");
    }
    if (OsConstants.S_ISLNK(st.st_mode)) {
      throw new GutmannShred.Skip("The original uses a symbolic link or reparse point. It was not overwritten.");
    }
    if (st.st_nlink > 1) {
      throw new GutmannShred.Skip("The original file has multiple hard links. It was not overwritten.");
    }
    FileDescriptor raw = Os.open(file.getAbsolutePath(), OsConstants.O_RDONLY | OsConstants.O_NOFOLLOW, 0);
    try {
      byte[] digest = digestFd(raw, st.st_size);
      return new GutmannShred.FileId(file.getAbsolutePath(), st.st_dev, st.st_ino, st.st_size, st.st_nlink, digest);
    } finally {
      try { Os.close(raw); } catch (ErrnoException ignored) {}
    }
  }

  private static byte[] digestFd(FileDescriptor fd, long size) throws Exception {
    MessageDigest sha = MessageDigest.getInstance("SHA-256");
    Os.lseek(fd, 0, OsConstants.SEEK_SET);
    byte[] buf = new byte[GutmannShred.CHUNK];
    long remaining = size;
    while (remaining > 0) {
      int n = Os.read(fd, buf, 0, (int) Math.min(buf.length, remaining));
      if (n <= 0) {
        throw new GutmannShred.Skip("The original file changed or was replaced. It was not overwritten.");
      }
      sha.update(buf, 0, n);
      remaining -= n;
    }
    Os.lseek(fd, 0, OsConstants.SEEK_SET);
    return sha.digest();
  }

  private static String realPath(ParcelFileDescriptor pfd, Uri uri) {
    try {
      String path = Os.readlink("/proc/self/fd/" + pfd.getFd());
      if (usablePath(path)) return path;
    } catch (ErrnoException ignored) {
    }
    try {
      String id = DocumentsContract.getDocumentId(uri);
      if (id != null && id.startsWith("primary:")) {
        File root = Environment.getExternalStorageDirectory();
        File file = new File(root, id.substring("primary:".length()));
        if (usablePath(file.getAbsolutePath()) && file.isFile()) return file.getAbsolutePath();
      }
    } catch (RuntimeException ignored) {
    }
    return null;
  }

  private static boolean usablePath(String path) {
    if (path == null || path.isEmpty()) return false;
    if (path.startsWith("/dev/") || path.contains("://") || path.startsWith("pipe:") || path.startsWith("socket:")) {
      return false;
    }
    return path.startsWith("/storage/") || path.startsWith("/mnt/") || path.startsWith("/data/media/");
  }

  private static byte[][] localRecipient(Vault vault, JSONArray ids) throws Exception {
    if (ids == null) return null;
    JSONObject status = vault.status();
    JSONArray identities = status.optJSONArray("identities");
    if (identities == null) return null;
    for (int i = 0; i < ids.length(); i++) {
      String id = ids.optString(i);
      for (int n = 0; n < identities.length(); n++) {
        if (id.equals(identities.getJSONObject(n).optString("id"))) {
          return vault.selectedPrivateKeys(id);
        }
      }
    }
    return null;
  }

  private static String label(Context context, Uri uri) {
    if (uri == null) return "(unknown)";
    try {
      FilesAPI.Doc doc = FilesAPI.inspect(context, uri);
      if (doc != null && doc.name != null && !doc.name.isEmpty()) return doc.name;
    } catch (Exception ignored) {
    }
    String path = uri.getPath();
    return path == null || path.isEmpty() ? uri.toString() : path;
  }

  private static void cancel(AppBridge bridge, Job job) {
    forget(job);
    bridge.finishJob(job, true, null, null);
  }

  private static void forget(Job job) {
    CAPTURED.remove(job);
    CAPTURE_REASON.remove(job);
  }

  private static void put(JSONObject result, String key, String value) {
    try {
      result.put(key, value);
    } catch (Exception ignored) {
    }
  }

  private static String message(Exception error) {
    return error.getMessage() == null ? "" : error.getMessage();
  }

  private static void wipe(byte[][] keys) {
    if (keys == null) return;
    for (byte[] key : keys) {
      if (key != null) java.util.Arrays.fill(key, (byte) 0);
    }
  }

  private static final class HashingReceiver implements Payload.Receiver {
    private final MessageDigest sha;

    HashingReceiver() throws Exception {
      sha = MessageDigest.getInstance("SHA-256");
    }

    public void start(Payload payload) {}
    public void directory(Payload.Row row) {}
    public OutputStream file(Payload.Row row) {
      return new OutputStream() {
        public void write(int b) { sha.update((byte) b); }
        public void write(byte[] b, int off, int len) { sha.update(b, off, len); }
      };
    }

    byte[] digest() { return sha.digest(); }
  }

  private static final class OsSink implements GutmannShred.Sink {
    private final FileDescriptor fd;
    OsSink(FileDescriptor fd) { this.fd = fd; }
    public void seek(long position) throws IOException {
      try {
        Os.lseek(fd, position, OsConstants.SEEK_SET);
      } catch (ErrnoException error) {
        throw wrap(error);
      }
    }
    public void write(byte[] data, int offset, int length) throws IOException {
      try {
        int pos = offset;
        int left = length;
        while (left > 0) {
          int wrote = Os.write(fd, data, pos, left);
          if (wrote <= 0) throw new GutmannShred.Interrupted();
          pos += wrote;
          left -= wrote;
        }
      } catch (ErrnoException error) {
        throw wrap(error);
      }
    }
    public void sync() throws IOException {
      try {
        Os.fsync(fd);
      } catch (ErrnoException error) {
        throw wrap(error);
      }
    }
    private static IOException wrap(ErrnoException error) {
      IOException io = new IOException(error.getMessage());
      io.initCause(error);
      return io;
    }
  }
}
