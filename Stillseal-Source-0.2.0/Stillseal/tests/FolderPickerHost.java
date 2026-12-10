package org.stillseal.app;

/** Destination boundary cases for Android's trusted local document provider. */
public final class FolderPickerHost {
  private static void check(String source, String destination, boolean inside) {
    if (FolderPicker.contains(source, destination) != inside) {
      throw new AssertionError(source + " / " + destination);
    }
  }

  public static void main(String[] args) {
    String source = "primary:Documents/Photos";
    check(source, source, true);
    check(source, source + "/Trip/Day", true);
    check(source, "primary:Documents", false);
    check(source, "primary:Documents/Photos2", false);
    check(source, "1234-ABCD:Documents/Photos", false);
    check(source, "home:Photos", true);
    check("home:Photos", source + "/Trip", true);
    check("home:", "primary:Documents/Photos", true);
    check("1234-ABCD:", "1234-ABCD:Vacation", true);
  }
}
