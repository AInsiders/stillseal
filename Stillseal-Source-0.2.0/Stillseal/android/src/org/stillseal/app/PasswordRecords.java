package org.stillseal.app;

import java.io.IOException;
import java.util.HashSet;
import java.util.Set;
import java.util.UUID;
import org.json.JSONArray;
import org.json.JSONObject;

/** Credential records in the authenticated vault. Only individual reads contain secrets. */
final class PasswordRecords {
  static final String MEMBER = "passwordManager";
  private static final int LIMIT = 1_000_000;
  private static final Set<String> OPS = Set.of("listPasswords", "getPassword", "copyPassword",
      "savePassword", "deletePassword", "savePasswordCategory", "deletePasswordCategory");

  private PasswordRecords() {}

  static boolean handles(String op) { return OPS.contains(op); }

  static boolean writes(String op) {
    return op.startsWith("save") || op.startsWith("delete");
  }

  private static IOException bad() {
    return new IOException("Invalid password manager records.");
  }

  private static String id(JSONObject row) throws Exception {
    Object value = row.get("id");
    if (!(value instanceof String) || !((String) value).matches("[0-9a-f]{32}")) throw bad();
    return (String) value;
  }

  private static String input(JSONObject row, String field, int limit, boolean name, boolean oneLine)
      throws Exception {
    Object item = row.has(field) ? row.get(field) : "";
    if (!(item instanceof String)) throw bad();
    String text = (String) item;
    if (name) text = text.replaceAll("^ +| +$", "");
    if (text.length() > limit || (name && text.isEmpty()))
      throw new IOException("Check the length of " + field + ".");
    for (int i = 0; i < text.length(); i++) {
      char c = text.charAt(i);
      if (Character.isHighSurrogate(c)) {
        if (++i == text.length() || !Character.isLowSurrogate(text.charAt(i))) throw bad();
      } else if (Character.isLowSurrogate(c) || (oneLine && (c <= 31 || c == 127))) throw bad();
    }
    return text;
  }

  private static JSONObject cleanEntry(JSONObject supplied, String id, JSONArray categories)
      throws Exception {
    String category = input(supplied, "categoryId", 32, false, true);
    if (!category.isEmpty() && find(categories, category) < 0)
      throw new IOException("Choose an existing category.");
    Object favorite = supplied.has("favorite") ? supplied.get("favorite") : false;
    if (!(favorite instanceof Boolean)) throw bad();
    JSONArray raw = supplied.has("fields") ? supplied.getJSONArray("fields") : new JSONArray();
    if (raw.length() > 16) throw bad();
    JSONArray fields = new JSONArray();
    for (int i = 0; i < raw.length(); i++) {
      JSONObject field = raw.getJSONObject(i);
      if (field.length() != 2) throw bad();
      fields.put(new JSONObject().put("label", input(field, "label", 64, true, true))
          .put("value", input(field, "value", 4096, false, false)));
    }
    return new JSONObject().put("id", id)
        .put("title", input(supplied, "title", 120, true, true))
        .put("username", input(supplied, "username", 512, false, true))
        .put("password", input(supplied, "password", 4096, false, false))
        .put("url", input(supplied, "url", 2048, false, true))
        .put("notes", input(supplied, "notes", 16384, false, false))
        .put("categoryId", category).put("favorite", favorite).put("fields", fields);
  }

  private static void boundJson(String raw) throws Exception {
    if (raw.length() > LIMIT) throw bad();
    int depth = 0;
    boolean quoted = false, escaped = false;
    for (int i = 0; i < raw.length(); i++) {
      char c = raw.charAt(i);
      if (quoted) {
        if (escaped) escaped = false;
        else if (c == '\\') escaped = true;
        else if (c == '"') quoted = false;
      } else if (c == '"') quoted = true;
      else if (c == '{' || c == '[') { if (++depth > 5) throw bad(); }
      else if (c == '}' || c == ']') { if (--depth < 0) throw bad(); }
    }
    if (depth != 0 || quoted) throw bad();
  }

  private static JSONObject read(JSONObject state) throws Exception {
    if (!state.has(MEMBER))
      return new JSONObject().put("categories", new JSONArray()).put("entries", new JSONArray());
    Object item = state.get(MEMBER);
    if (!(item instanceof String)) throw bad();
    String raw = (String) item;
    boundJson(raw);
    return new JSONObject(raw);
  }

  static void validateState(JSONObject state) throws Exception {
    if (state.optJSONObject("identities") == null || state.optJSONObject("contacts") == null)
      throw bad();
    int expected = 2;
    if (state.has(MEMBER)) expected++;
    if (state.has(SettingsRecords.MEMBER)) expected++;
    if (state.length() != expected) throw bad();
    SettingsRecords.validate(state);
    JSONObject manager = read(state);
    JSONArray categories = manager.getJSONArray("categories");
    JSONArray entries = manager.getJSONArray("entries");
    if (manager.length() != 2 || categories.length() > 100 || entries.length() > 1000) throw bad();
    Set<String> ids = new HashSet<>(), names = new HashSet<>();
    for (int i = 0; i < categories.length(); i++) {
      JSONObject row = categories.getJSONObject(i);
      String name = input(row, "name", 64, true, true);
      if (row.length() != 2 || !name.equals(row.get("name")) || !ids.add(id(row)) || !names.add(name))
        throw bad();
    }
    ids.clear();
    for (int i = 0; i < entries.length(); i++) {
      JSONObject row = entries.getJSONObject(i);
      if (row.length() != 9 || !ids.add(id(row))) throw bad();
      JSONObject cleaned = cleanEntry(row, id(row), categories);
      for (String field : new String[] {"title","username","password","url","notes","categoryId","favorite"})
        if (!cleaned.get(field).equals(row.get(field))) throw bad();
    }
  }

  private static int find(JSONArray rows, String id) throws Exception {
    for (int i = 0; i < rows.length(); i++)
      if (id.equals(id(rows.getJSONObject(i)))) return i;
    return -1;
  }

  private static int locate(JSONArray rows, String id) throws Exception {
    int index = find(rows, id);
    if (index < 0) throw new IOException("This password manager item is unavailable.");
    return index;
  }

  private static String newId(JSONArray rows) throws Exception {
    String id;
    do { id = UUID.randomUUID().toString().replace("-", ""); } while (find(rows, id) >= 0);
    return id;
  }

  static Object operate(JSONObject state, String op, JSONObject data) throws Exception {
    JSONObject manager = read(state);
    JSONArray categories = manager.getJSONArray("categories");
    JSONArray entries = manager.getJSONArray("entries");
    if ("listPasswords".equals(op)) {
      JSONArray summaries = new JSONArray();
      for (int i = 0; i < entries.length(); i++) {
        JSONObject entry = entries.getJSONObject(i);
        JSONObject row = new JSONObject();
        for (String field : new String[] {"id","title","username","categoryId","favorite"})
          row.put(field, entry.get(field));
        summaries.put(row);
      }
      return new JSONObject().put("categories", categories).put("entries", summaries);
    }
    String id = input(data, "id", 32, false, true);
    if ("copyPassword".equals(op) || "getPassword".equals(op)) {
      JSONObject row = entries.getJSONObject(locate(entries, id));
      if ("getPassword".equals(op)) return row;
      String secret = row.getString("password");
      if (secret.isEmpty()) throw new IOException("This entry has no password to copy.");
      return secret;
    }
    Object result = true;
    switch (op) {
      case "savePasswordCategory":
        String name = input(data, "name", 64, true, true);
        for (int i = 0; i < categories.length(); i++) {
          JSONObject row = categories.getJSONObject(i);
          if (!id.equals(id(row)) && row.getString("name").equals(name))
            throw new IOException("A category with that name already exists.");
        }
        int categoryIndex;
        if (id.isEmpty()) {
          if (categories.length() >= 100) throw new IOException("Too many categories.");
          categoryIndex = categories.length();
          id = newId(categories);
        } else categoryIndex = locate(categories, id);
        categories.put(categoryIndex, new JSONObject().put("id", id).put("name", name));
        result = id;
        break;
      case "savePassword":
        JSONObject entry = data.getJSONObject("entry");
        id = input(entry, "id", 32, false, true);
        int entryIndex;
        if (id.isEmpty()) {
          if (entries.length() >= 1000) throw new IOException("Too many password entries.");
          entryIndex = entries.length();
          id = newId(entries);
        } else entryIndex = locate(entries, id);
        entries.put(entryIndex, cleanEntry(entry, id, categories));
        result = id;
        break;
      case "deletePasswordCategory":
        categories.remove(locate(categories, id));
        for (int i = 0; i < entries.length(); i++) {
          JSONObject row = entries.getJSONObject(i);
          if (id.equals(row.getString("categoryId"))) row.put("categoryId", "");
        }
        break;
      case "deletePassword":
        entries.remove(locate(entries, id));
        break;
      default:
        throw bad();
    }
    if (categories.length() == 0 && entries.length() == 0) state.remove(MEMBER);
    else {
      String records = manager.toString();
      if (records.length() > LIMIT) throw new IOException("The password collection reached its size limit.");
      state.put(MEMBER, records);
    }
    return result;
  }
}
