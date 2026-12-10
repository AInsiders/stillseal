package org.stillseal.app;

import android.app.AlertDialog;
import android.content.Context;
import android.net.Uri;
import android.provider.DocumentsContract;
import android.widget.Toast;
import java.io.IOException;

/** Navigation and destination checks for Android's local document-tree picker. */
final class FolderPicker {
  private static final String STORAGE = "com.android.externalstorage.documents";

  private FolderPicker() {}

  private static boolean savingFolder(AppBridge.Job job) {
    return "encrypt".equals(job.op) && "folder".equals(job.data.optString("mode"));
  }

  static String labelDestination(AppBridge.Job job, AlertDialog.Builder dialog) {
    if (!savingFolder(job)) return "Choose folder";
    dialog.setTitle("Save encrypted folder")
        .setMessage("Name the archive, then choose a destination outside the source folder.");
    return "Choose destination";
  }

  // A tree grant can refer to its root, or to a specific document within it (drag and drop).
  private static String selectedId(Uri uri) {
    if (uri == null || !STORAGE.equals(uri.getAuthority()) || !DocumentsContract.isTreeUri(uri)) {
      return null;
    }
    return uri.getPathSegments().size() == 2
        ? DocumentsContract.getTreeDocumentId(uri) : DocumentsContract.getDocumentId(uri);
  }

  // The trusted ExternalStorageProvider exposes Documents as both home: and primary:Documents.
  private static String storageId(String id) {
    if (id.startsWith("home:")) {
      String relative = id.substring("home:".length());
      return relative.isEmpty() ? "primary:Documents" : "primary:Documents/" + relative;
    }
    return id;
  }

  static void validateSource(AppBridge.Job job, Uri selection) throws IOException {
    if ("drop".equals(job.op) && job.initialDirectory != null) {
      String confirmed = selectedId(selection);
      String dropped = DocumentsContract.getDocumentId(job.initialDirectory);
      if (confirmed == null || !storageId(dropped).equals(storageId(confirmed))) {
        throw new IOException("Choose the dropped folder itself to include all of its contents.");
      }
    } else if ("pickInput".equals(job.op) && "folder".equals(job.data.optString("mode"))
        && selectedId(selection) == null) {
      throw new IOException("Open the source folder on internal storage or your SD card and tap Use this folder.");
    }
  }

  static boolean contains(String folderId, String destinationId) {
    String folder = storageId(folderId);
    String destination = storageId(destinationId);
    return destination.equals(folder) || destination.startsWith(folder.endsWith(":") ? folder : folder + "/");
  }

  static void requireOutside(Context context, FilesAPI.Doc source, FilesAPI.Doc destination)
      throws IOException {
    String sourceId = DocumentsContract.getDocumentId(source.uri);
    String destinationId = DocumentsContract.getDocumentId(destination.uri);
    if (contains(sourceId, destinationId)
        || DocumentsContract.isChildDocument(context.getContentResolver(), source.uri, destination.uri)) {
      throw new IOException("Choose a destination outside the folder you’re encrypting.");
    }
  }

  static Uri initialDirectory(AppBridge.Job job) {
    if (job.initialDirectory != null || !savingFolder(job)) return job.initialDirectory;
    String id = selectedId(job.input);
    if (id == null) return null;
    id = storageId(id);
    int slash = id.lastIndexOf('/');
    int colon = id.indexOf(':');
    if (colon < 0) return null;
    String parent = slash > colon ? id.substring(0, slash) : id.substring(0, colon + 1);
    return DocumentsContract.buildDocumentUri(STORAGE, parent);
  }

  static boolean retryDestination(AppBridge bridge, AppBridge.Job job, Uri destination) {
    if (!savingFolder(job)) return false;
    try {
      String sourceId = selectedId(job.input);
      String destinationId = selectedId(destination);
      if (sourceId == null) throw new IllegalArgumentException("Choose the source folder again.");
      String message;
      if (destinationId == null) {
        message = "Choose a destination on internal storage or your SD card.";
      } else if (contains(sourceId, destinationId)) {
        message = "Choose a destination outside the folder you’re encrypting.";
      } else {
        return false;
      }
      Toast.makeText(bridge.host(), message, Toast.LENGTH_LONG).show();
      bridge.chooseDestination(job);
    } catch (RuntimeException unavailable) {
      bridge.finishJob(job, false, "Could not open the selected folder. Choose the folders again.", null);
    }
    return true;
  }
}
