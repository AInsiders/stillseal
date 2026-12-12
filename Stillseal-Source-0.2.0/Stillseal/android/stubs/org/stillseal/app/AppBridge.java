package org.stillseal.app;

import android.net.Uri;
import android.view.DragAndDropPermissions;
import java.util.concurrent.atomic.AtomicBoolean;
import org.json.JSONObject;

/** Compiler view of AppBridge. Excluded from the rebuilt DEX. */
final class AppBridge {
  static final class Job {
    final AtomicBoolean cancel = new AtomicBoolean();
    final JSONObject data = new JSONObject();
    final String op = null;
    Uri initialDirectory;
    Uri input;
    Uri tree;
    String name;
  }

  MainActivity host() { return null; }
  Vault vault() { return null; }
  void runJob(Job job) {}
  void chooseDestination(Job job) {}
  void finishJob(Job job, boolean ok, Object value, JSONObject state) {}
  void emitProgress(Job job, int percent, String message) {}
  void drop(Uri uri, DragAndDropPermissions permissions) {}
}
