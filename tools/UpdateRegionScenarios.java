import VASSAL.build.module.BasicCommandEncoder;
import VASSAL.counters.BasicPiece;
import VASSAL.counters.Decorator;
import VASSAL.tools.SequenceEncoder;
import VASSAL.tools.io.DeobfuscatingInputStream;
import VASSAL.tools.io.ObfuscatingOutputStream;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;
import java.util.zip.*;
import javax.xml.parsers.DocumentBuilderFactory;
import org.w3c.dom.Element;

/** Surgical scenario migration using the installed VASSAL codecs unchanged.
 * Does not execute commands, refresh counters, replace prototypes, or use player preferences.
 */
public final class UpdateRegionScenarios {
  static final char COMMAND = 27;
  static final String PREFIX = "RU_Region_";
  static List<String> additions;
  static String anchor;
  static int changed, existing, pieces;

  static List<String> split(String text, char delimiter) {
    var result = new ArrayList<String>();
    var decoder = new SequenceEncoder.Decoder(text, delimiter);
    while (decoder.hasMoreTokens()) result.add(decoder.nextToken());
    return result;
  }
  static String join(List<String> fields, char delimiter) {
    var encoder = new SequenceEncoder(delimiter);
    for (String field : fields) encoder.append(field);
    return encoder.getValue();
  }
  static void require(boolean condition, String message) {
    if (!condition) throw new IllegalArgumentException(message);
  }
  static String prototype(Path file) throws Exception {
    var factory = DocumentBuilderFactory.newInstance();
    factory.setFeature("http://apache.org/xml/features/disallow-doctype-decl", true);
    var nodes = factory.newDocumentBuilder().parse(file.toFile())
        .getElementsByTagName("VASSAL.build.module.PrototypeDefinition");
    String result = null;
    for (int i = 0; i < nodes.getLength(); i++) {
      var element = (Element) nodes.item(i);
      if (element.getAttribute("name").equals("Unit_MAIN")) {
        require(result == null, "Duplicate Unit_MAIN");
        result = element.getTextContent();
      }
    }
    require(result != null, "Missing Unit_MAIN");
    return result;
  }
  static void configure(Path original, Path updated) throws Exception {
    var old = split(prototype(original), '/');
    var fresh = split(prototype(updated), '/');
    require(old.size() == 4 && fresh.size() == 4, "Invalid prototype fields");
    anchor = split(old.get(2), '\t').get(0);
    require(!old.get(2).contains(PREFIX), "Source already includes region menu");
    additions = new ArrayList<>();
    String type = fresh.get(2), state = fresh.get(3);
    var encoder = new BasicCommandEncoder();
    while (!type.equals(old.get(2))) {
      var t = split(type, '\t');
      var s = split(state, '\t');
      require(t.size() == 2 && s.size() == 2 && s.get(0).isEmpty(), "Non-additive adapter");
      Decorator trait = encoder.createDecorator(t.get(0), new BasicPiece("piece;;;;"));
      require(trait != null && trait.myGetState().isEmpty(), "Stateful/unknown adapter trait");
      additions.add(t.get(0)); type = t.get(1); state = s.get(1);
      require(additions.size() <= 32, "Adapter too long");
    }
    require(additions.size() == 17 && state.equals(old.get(3)), "Adapter changed original state");
    require(fresh.get(2).contains(PREFIX), "Missing region menu adapter");
  }
  static String piece(String command) {
    var fields = split(command, '/');
    require(fields.size() == 4 && fields.get(0).equals("+"), "Unexpected AddPiece fields");
    pieces++;
    String type = fields.get(2), state = fields.get(3);
    // Avoid parsing large unrelated card/marker trait chains.
    String description = anchor.substring(0, anchor.lastIndexOf(';'));
    if (!type.contains(description)) {
      require(!type.contains(PREFIX), "Adapter found on an unrelated piece");
      return command;
    }
    var outerTypes = new ArrayList<String>();
    var outerStates = new ArrayList<String>();
    for (int depth = 0; depth < 1024; depth++) {
      var t = split(type, '\t');
      var s = split(state, '\t');
      require(t.size() == 2 && s.size() == 2, "Unit trait/state nesting changed");
      if (t.get(0).equals(additions.get(0))) {
        for (String addition : additions) {
          t = split(type, '\t'); s = split(state, '\t');
          require(t.size() == 2 && s.size() == 2 && t.get(0).equals(addition)
              && s.get(0).isEmpty(), "Partial region adapter");
          type = t.get(1); state = s.get(1);
        }
        require(split(type, '\t').get(0).equals(anchor), "Adapter on wrong trait");
        existing++; return command;
      }
      if (t.get(0).equals(anchor)) {
        require(!fields.get(2).contains(PREFIX), "Partial region adapter");
        // Wrapping both tails preserves every existing trait's own state exactly.
        String originalType = type, originalState = state;
        for (int i = additions.size() - 1; i >= 0; i--) {
          type = join(List.of(additions.get(i), type), '\t');
          state = join(List.of("", state), '\t');
        }
        String strippedType = type, strippedState = state;
        for (String addition : additions) {
          var checkType = split(strippedType, '\t'); var checkState = split(strippedState, '\t');
          require(checkType.get(0).equals(addition) && checkState.get(0).isEmpty(), "Bad wrapper");
          strippedType = checkType.get(1); strippedState = checkState.get(1);
        }
        require(originalType.equals(strippedType) && originalState.equals(strippedState),
            "Original unit type/state changed");
        for (int i = outerTypes.size() - 1; i >= 0; i--) {
          type = join(List.of(outerTypes.get(i), type), '\t');
          state = join(List.of(outerStates.get(i), state), '\t');
        }
        fields.set(2, type); fields.set(3, state); changed++;
        return join(fields, '/');
      }
      outerTypes.add(t.get(0)); outerStates.add(s.get(0));
      type = t.get(1); state = s.get(1);
    }
    throw new IllegalArgumentException("Unit_MAIN anchor not found");
  }
  static String commands(String command, int depth) {
    require(depth < 32, "Command nesting too deep");
    if (command.indexOf(COMMAND) >= 0) {
      var parts = split(command, COMMAND);
      boolean modified = false;
      for (int i = 0; i < parts.size(); i++) {
        String before = parts.get(i), after = commands(before, depth + 1);
        if (!after.equals(before)) { parts.set(i, after); modified = true; }
      }
      return modified ? join(parts, COMMAND) : command;
    }
    return command.startsWith("+/") ? piece(command) : command;
  }
  public static void main(String[] args) throws Exception {
    require(args.length >= 4 && args.length % 2 == 0,
        "usage: UpdateRegionScenarios original.xml updated.xml input.vsav output.savedGame [...]");
    configure(Path.of(args[0]), Path.of(args[1]));
    for (int i = 2; i < args.length; i += 2) {
      changed = existing = pieces = 0;
      String original;
      try (var zip = new ZipFile(args[i])) {
        require(zip.size() == 1 && zip.getEntry("savedGame") != null, "Unexpected scenario archive");
        try (var in = new DeobfuscatingInputStream(zip.getInputStream(zip.getEntry("savedGame")))) {
          original = new String(in.readAllBytes(), StandardCharsets.UTF_8);
        }
      }
      require(original.startsWith("begin_save") && original.endsWith("end_save"), "Not a saved scenario");
      String updated = commands(original, 0);
      require(changed + existing > 0, "No scenario units migrated");
      try (var out = new ObfuscatingOutputStream(Files.newOutputStream(Path.of(args[i + 1])), (byte) 0)) {
        out.write(updated.getBytes(StandardCharsets.UTF_8));
      }
      try (var in = new DeobfuscatingInputStream(Files.newInputStream(Path.of(args[i + 1])))) {
        require(updated.equals(new String(in.readAllBytes(), StandardCharsets.UTF_8)), "Native stream round trip failed");
      }
      System.out.println(Path.of(args[i]).getFileName() + ": pieces=" + pieces
          + " updated=" + changed + " already_updated=" + existing);
    }
  }
}
