package org.stillseal.app;

import android.icu.lang.UCharacter;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.text.Normalizer;
import java.util.HashMap;
import java.util.HashSet;
import java.util.Map;
import java.util.Set;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** Original path validation and component mapping for the local document provider. */
final class PayloadNames {
  private static final Pattern RESERVED = Pattern.compile(
      "^(con|prn|aux|nul|com[1-9¹²³]|lpt[1-9¹²³])(?:\\.|$)", Pattern.CASE_INSENSITIVE);
  private static final Pattern EXTENSION = Pattern.compile("\\.[A-Za-z0-9]{1,12}$");

  private PayloadNames() {}

  static String fold(String s) {
    return UCharacter.foldCase(Normalizer.normalize(s, Normalizer.Form.NFC), true);
  }

  static String comparison(Payload payload, String path) {
    return payload.version == 1 ? fold(path) : path;
  }

  static String name(String name, int version) throws IOException {
    if (name == null || name.isEmpty() || name.equals(".") || name.equals("..")
        || name.contains("/") || name.codePointCount(0, name.length()) > 255)
      throw new IOException("An original name is unsafe or unsupported.");
    if (version == 1 && (name.endsWith(".") || name.endsWith(" ") || name.contains("\\")
        || name.contains(":") || RESERVED.matcher(name).find() || bytes(name) > 255))
      throw new IOException("An original name is unsafe or unsupported.");
    for (int i = 0; i < name.length(); ) {
      int c = name.codePointAt(i);
      int type = Character.getType(c);
      if (type == Character.CONTROL || type == Character.SURROGATE
          || (type == Character.FORMAT && (version == 1 || (c != 0x200c && c != 0x200d))))
        throw new IOException("An original name contains unsafe characters.");
      i += Character.charCount(c);
    }
    return name;
  }

  static String archiveName(String value) throws IOException { return name(value, 2); }

  static void check(Payload payload, String value) throws IOException { name(value, payload.version); }

  static void receivedVersion(Payload payload, long version) throws IOException {
    if (version != 1 && version != 2) throw new IOException("Unsupported Stillseal payload version.");
    payload.version = (int) version;
  }

  static void chooseVersion(Payload payload) {
    Set<String> paths = new HashSet<>();
    payload.version = 1;
    try {
      if (!payload.root.isEmpty()) name(payload.root, 1);
      for (Payload.Row row : payload.rows) {
        if (row.path.isEmpty()) continue;
        for (String component : row.path.split("/", -1)) name(component, 1);
        if (!paths.add(fold(row.path))) {
          payload.version = 2;
          return;
        }
      }
    } catch (IOException extended) {
      payload.version = 2;
    }
  }

  private static int bytes(String name) { return name.getBytes(StandardCharsets.UTF_8).length; }

  private static String parent(String path) {
    int last = path.lastIndexOf('/');
    return last < 0 ? "" : path.substring(0, last);
  }

  private static String component(String path) { return path.substring(path.lastIndexOf('/') + 1); }

  private static boolean local(String name) {
    return bytes(name) <= 255 && !name.endsWith(".") && !name.endsWith(" ")
        && !name.contains("\\") && !name.contains(":") && !RESERVED.matcher(name).find()
        && name.chars().noneMatch(c -> "<>\"|?*".indexOf(c) >= 0);
  }

  static final class Plan {
    final Map<String, String> children = new HashMap<>();
    final String root;
    int renamed;

    Plan(Payload payload) {
      root = choose(payload.root, 0, new HashSet<>(), new HashSet<>());
      Map<String, Set<String>> reserved = new HashMap<>();
      Map<String, Set<String>> used = new HashMap<>();
      for (Payload.Row row : payload.rows) {
        if (!row.path.isEmpty()) reserved.computeIfAbsent(parent(row.path), ignored -> new HashSet<>())
            .add(fold(component(row.path)));
      }
      for (int i = 0; i < payload.rows.size(); i++) {
        String path = payload.rows.get(i).path;
        if (path.isEmpty()) continue;
        String parent = parent(path);
        children.put(path, choose(component(path), i + 1,
                     used.computeIfAbsent(parent, ignored -> new HashSet<>()), reserved.get(parent)));
      }
    }

    private String choose(String name, int index, Set<String> used, Set<String> reserved) {
      if (local(name) && used.add(fold(name))) return name;
      Matcher match = EXTENSION.matcher(name);
      String ext = match.find() ? match.group() : "";
      String candidate = "restored-" + index + ext;
      for (int n = 1; reserved.contains(fold(candidate)) || used.contains(fold(candidate)); n++)
        candidate = "restored-" + index + "-" + n + ext;
      used.add(fold(candidate));
      renamed++;
      return candidate;
    }

    String child(String path) throws IOException {
      String local = children.get(path);
      if (local == null) throw new IOException("The archive changed during restoration.");
      return local;
    }
  }
}
