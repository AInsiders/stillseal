package org.stillseal.app;

import android.content.Context;
import android.net.Uri;
import java.io.File;
import java.util.List;
import java.util.concurrent.atomic.AtomicBoolean;
import org.json.JSONObject;

/** Compiler view of ArchiveOps. Excluded from the rebuilt DEX. */
final class ArchiveOps {
  interface Progress {
    void update(long done, long total);
  }

  static final class ReadResult {
    byte[] hash;
    Payload payload;
    int signer;
  }

  static File temp(Context context) { return null; }
  static JSONObject encryptWithStage(Context context, String kind, String text, Uri input,
      List<byte[]> recipients, byte[] signer, Uri destination, String name,
      Progress progress, AtomicBoolean cancel, File zip) { return null; }
  static void snapshot(Context context, String mode, String text, Uri source, File dest,
      AtomicBoolean cancel, Progress progress) {}
  static ReadResult read(Context context, File source, byte[][] privateKeys, byte[][] trusted,
      Payload.Receiver receiver, AtomicBoolean cancel, Progress progress, int start, int end) {
    return null;
  }
  static void release(File file) {}
}
