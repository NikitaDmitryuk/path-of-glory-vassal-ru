import VASSAL.build.GameModule;
import VASSAL.counters.BasicPiece;
import VASSAL.i18n.Localization;
import VASSAL.i18n.Resources;
import VASSAL.i18n.Translation;
import VASSAL.tools.DataArchive;
import java.lang.reflect.Field;
import java.nio.file.Path;
import java.util.Locale;
import java.util.Properties;
import java.util.Arrays;
import java.util.Set;
import java.util.TreeSet;
import java.util.ArrayList;
import java.util.zip.ZipFile;
import javax.xml.parsers.DocumentBuilderFactory;
import org.w3c.dom.Element;

/** Headless native loader check, not a graphical game-play acceptance test.
 *
 * The fixture omits GameModule's JFrame constructor. The installed engine's
 * Translation.addTo/getBundle, Localization.addTranslation/translate and
 * BasicPiece localized/unlocalized APIs run unchanged against the real archive.
 * No engine classes, application preferences or on-disk files are patched.
 */
public final class CheckVassalLocalization {
  public static final class HeadlessModule extends GameModule {
    DataArchive archive;
    private HeadlessModule() { super(null); } // Never called: JFrame is unnecessary.
    @Override public DataArchive getDataArchive() { return archive; }
    @Override public Object getProperty(Object key) { return null; }
    @Override public Object getLocalizedProperty(Object key) { return null; }
    @Override public boolean isLocalizationEnabled() { return true; }
    @Override public void initFrameTitle() { /* No window in this lookup fixture. */ }
  }

  private static Field field(Class<?> owner, String name) throws Exception {
    Field f = owner.getDeclaredField(name);
    f.setAccessible(true);
    return f;
  }

  private static HeadlessModule fixture(DataArchive archive) throws Exception {
    // Allocate only our fixture without invoking GameModule's GUI constructor.
    Class<?> type = Class.forName("sun.misc.Unsafe");
    Object unsafe = field(type, "theUnsafe").get(null);
    HeadlessModule module = (HeadlessModule) type.getMethod("allocateInstance", Class.class)
        .invoke(unsafe, HeadlessModule.class);
    module.archive = archive;
    return module;
  }

  private static void equal(Object expected, Object actual, String label) {
    if (!expected.equals(actual)) throw new AssertionError(label + ": " + actual);
  }

  public static void main(String[] args) throws Exception {
    if (args.length != 1) throw new IllegalArgumentException("usage: CheckVassalLocalization module.vmod");
    // Isolate incidental engine logging/preferences in this verification process.
    System.setProperty("user.home", java.nio.file.Files.createTempDirectory("pog-vassal-lookup-").toString());
    Path path = Path.of(args[0]);
    var factory = DocumentBuilderFactory.newInstance();
    factory.setFeature("http://apache.org/xml/features/disallow-doctype-decl", true);
    factory.setFeature("http://xml.org/sax/features/external-general-entities", false);
    factory.setFeature("http://xml.org/sax/features/external-parameter-entities", false);
    Locale original = Locale.getDefault();
    Locale resourceLocale = Resources.getLocale();
    Object previousModule = field(GameModule.class, "theModule").get(null);
    Object previousLocalization = field(Localization.class, "instance").get(null);
    try (ZipFile zip = new ZipFile(path.toFile()); DataArchive archive = new DataArchive(path.toString())) {
      var doc = factory.newDocumentBuilder().parse(zip.getInputStream(zip.getEntry("buildFile.xml")));
      var languages = doc.getElementsByTagName("VASSAL.i18n.Translation");
      Set<String> registered = new TreeSet<>();
      for (int i = 0; i < languages.getLength(); i++)
        registered.add(((Element) languages.item(i)).getAttribute("locale").replace(",", ""));
      Set<String> supported = new TreeSet<>();
      for (Locale locale : Resources.getSupportedLocales()) supported.add(locale.getLanguage());
      supported.add("ru");
      if (!registered.containsAll(supported))
        throw new AssertionError("engine supports unregistered languages: " + supported + " vs " + registered);
      equal(registered.size(), languages.getLength(), "unique language registrations");
      Properties russian = new Properties();
      russian.load(zip.getInputStream(zip.getEntry("Module_ru.properties")));
      for (String code : registered) {
        Properties alias = new Properties();
        alias.load(zip.getInputStream(zip.getEntry("Module_" + code + ".properties")));
        equal(russian, alias, "Russian alias " + code);
      }
      byte[] donor = zip.getInputStream(zip.getEntry("original-localization/Module_es.properties")).readAllBytes();
      if (Arrays.equals(donor, zip.getInputStream(zip.getEntry("Module_es.properties")).readAllBytes()))
        throw new AssertionError("Spanish alias was not localized");
      var localeTags = new ArrayList<String>(registered);
      localeTags.addAll(Arrays.asList("en-US", "ru-RU", "es-ES"));
      for (String localeTag : localeTags) {
        Locale locale = Locale.forLanguageTag(localeTag);
        Locale.setDefault(locale);
        Resources.setLocale(locale); // Process-local fixture only; no preference writes.
        field(Localization.class, "instance").set(null, null);
        HeadlessModule module = fixture(archive);
        field(GameModule.class, "theModule").set(null, module);
        for (int i = 0; i < languages.getLength(); i++) {
          Element entry = (Element) languages.item(i);
          String code = entry.getAttribute("locale");
          if (!registered.contains(code.replace(",", ""))) throw new AssertionError("unexpected locale " + code);
          Translation translation = new Translation();
          translation.setAttribute("locale", code);
          translation.addTo(module);
        }
        Localization nativeLoader = Localization.getInstance();
        nativeLoader.translate(); // Loads only registered root / language bundles.
        if (!nativeLoader.isTranslationComplete()) throw new AssertionError("loader did not finish");
        for (String key : russian.stringPropertyNames())
          equal(russian.getProperty(key), nativeLoader.translate(key, "MISSING"), localeTag + " " + key);
        equal("Scenarios", nativeLoader.translate("missing.key", "Scenarios"), "English fallback");
        equal("Сценарии", nativeLoader.translate("PredefinedSetup.Scenarios.name", "Scenarios"), "scenario menu");
        equal("Взять карты", nativeLoader.translate("ToolbarMenu.Draw.tooltip", "Draw Cards"), "toolbar");
        for (String deck : new String[] {"Discard Pile", "Limited War Deck", "Total War Deck",
                                          "Removed Cards", "AP Combat Cards", "CP Combat Cards"}) {
          String label = nativeLoader.translate("Piece." + deck, deck);
          var rendered = new javax.swing.JLabel(label);
          rendered.setFont(new java.awt.Font("Serif", java.awt.Font.BOLD, 40));
          if (!javax.swing.plaf.basic.BasicHTML.isHTMLString(label)
                || rendered.getPreferredSize().width >= 375
                || rendered.getPreferredSize().height >= rendered.getFontMetrics(rendered.getFont()).getHeight()) {
            throw new AssertionError("Oversized deck label: " + deck + " " + rendered.getPreferredSize());
          }
        }
        String cardText = "May not be played after CP War Commitment Level is Total War. Add 1 VP.";
        var values = new java.util.HashMap<String, String>(java.util.Map.of(
            "BasicName", "Reichstag Truce", "CardNum", "9", "Extra", "",
            "CardText", cardText, "location", "Turn 1"));
        values.put("CP_AR_Match", "3");
        var reportProps = new VASSAL.build.module.properties.PropertySource() {
          public Object getProperty(Object key) { return values.get(key); }
          public Object getLocalizedProperty(Object key) { return getProperty(key); }
        };
        values.put("PlayerSide", "Central Powers");
        values.put("Turn", "20");
        values.put("Turn Name", "Winter 1919");
        String report = nativeLoader.translate("TurnTracker.Turn.reportFormat", "MISSING");
        equal("`<b>##################################################<br>* Центральные державы — переход к ходу 20 (Зима 1919)."
                + "<br>* ##################################################</b>",
            new VASSAL.tools.FormattedString(report).getText(reportProps), "turn report");
        values.put("ScoreStringEvents", "Reichstag Truce: +1, Lusitania: -1, Unknown event: +3");
        String scoring = "!Event Summary: <i>$ScoreStringEvents$</i>";
        equal("!Итог событий: <i>ПЕРЕМИРИЕ В РЕЙХСТАГЕ: +1, ЛУЗИТАНИЯ: -1, Unknown event: +3</i>",
            new VASSAL.tools.FormattedString(nativeLoader.translate("Piece." + scoring, scoring))
                .getLocalizedText(reportProps), "event scoring and fallback");
        String regions = "!Victory Site Summary: <i>$ScoreString$</i>";
        values.put("ScoreString", "Vienna: -1");
        equal("!Итог регионов ПО: <i>Vienna: -1</i>",
            new VASSAL.tools.FormattedString(nativeLoader.translate("Piece." + regions, regions))
                .getLocalizedText(reportProps), "geographic names in scoring");
        String name = russian.getProperty("Piece.Reichstag Truce");
        String effect = russian.getProperty("Piece." + cardText);
        String play = "<b>Central Powers play #$CardNum$ - $BasicName$ for the event.  $Extra$</b>";
        String marker = "!<b>$BasicName$ marker placed at $location$.</b>";
        String detail = "<i><b>$BasicName$:</b> $CardText$</i>";
        equal("<b>Действие 3: Центральные державы разыгрывают №9 - " + name + " как событие.  </b>",
            new VASSAL.tools.FormattedString(nativeLoader.translate("Piece." + play, play))
                .getLocalizedText(reportProps), "event report");
        equal("<i><b>" + name + ":</b> " + effect + "</i>",
            new VASSAL.tools.FormattedString(nativeLoader.translate("Piece." + detail, detail))
                .getLocalizedText(reportProps), "event details");
        values.put("Ops", "4");
        values.put("RevealName", "Reichstag Truce (1)");
        String cpReveal = "<span style=\"color:#4b4b4b;\"><b>$Ops$ / $RevealName$ </b>- $Extra$$CardText$";
        equal("<span style=\"color:#4b4b4b;\"><b>4 / " + name + " (1) </b>- " + effect,
            new VASSAL.tools.FormattedString(nativeLoader.translate("Piece." + cpReveal, cpReveal))
                .getLocalizedText(reportProps), "Central Powers hand reveal");
        values.put("BasicName", "Air Superiority");
        values.put("RevealName", "Air Superiority (CC)");
        values.put("Ops", "2");
        values.put("Extra", "<i>★</i> ");
        String alliedText = "A BR or FR attack adds +1 drm. ANA, AUS, CND, or PT do not qualify as BR for this purpose.";
        values.put("CardText", alliedText);
        String apReveal = "~<b>$Ops$ / $RevealName$ </b>- $Extra$$CardText$";
        equal("~<b>2 / " + russian.getProperty("Piece.Air Superiority") + " (БК) </b>- <i>★</i> "
                + russian.getProperty("Piece." + alliedText),
            new VASSAL.tools.FormattedString(nativeLoader.translate("Piece." + apReveal, apReveal))
                .getLocalizedText(reportProps), "Allied Powers hand reveal");
        values.put("BasicName", "German Reinforcements");
        values.put("RevealName", "German Reinforcements");
        values.put("Ops", "3");
        values.put("Extra", "(9th Army)");
        values.remove("CardText");
        equal("<span style=\"color:#4b4b4b;\"><b>3 / НЕМЕЦКИЕ ПОДКРЕПЛЕНИЯ </b>- (9-я армия)",
            new VASSAL.tools.FormattedString(nativeLoader.translate("Piece." + cpReveal, cpReveal))
                .getLocalizedText(reportProps), "reinforcements in a revealed hand");
        values.put("BasicName", "Reichstag Truce");
        values.put("CardText", cardText);
        values.put("Extra", "");
        var markerFormat = new VASSAL.tools.FormattedString(nativeLoader.translate("Piece." + marker, marker));
        equal("!<b>" + name + " — жетон поставлен в ячейку хода 1.</b>",
            markerFormat.getLocalizedText(reportProps), "marker on turn track");
        values.put("location", "Berlin");
        equal("!<b>" + name + " — жетон поставлен в Berlin.</b>",
            markerFormat.getLocalizedText(reportProps), "marker in geographical location");
        BasicPiece piece = new BasicPiece("piece;;;;Guns of August");
        String type = piece.getType();
        equal("Guns of August", piece.getName(), "underlying event name");
        equal("Guns of August", piece.getProperty("BasicName"), "underlying BasicName");
        equal(russian.getProperty("Piece.Guns of August"), piece.getLocalizedName(), "localized event name");
        equal(type, piece.getType(), "piece serialization unchanged");
        equal(locale, Resources.getLocale(), "application locale unchanged by module loader");
        System.out.println("PASS locale=" + localeTag + " native_keys=" + russian.size()
            + " module=Russian identifiers=English locale=unchanged");
      }
    } finally {
      Locale.setDefault(original);
      Resources.setLocale(resourceLocale);
      field(GameModule.class, "theModule").set(null, previousModule);
      field(Localization.class, "instance").set(null, previousLocalization);
    }
  }
}
