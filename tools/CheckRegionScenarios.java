import VASSAL.build.GameModule;
import VASSAL.tools.DataArchive;
import VASSAL.command.*;
import VASSAL.counters.*;
import VASSAL.tools.SequenceEncoder;
import java.util.*;
/** Optional full-engine verification; requires an X display and an isolated user.home.
 * Usage: CheckRegionScenarios module.vmod original.vsav updated.vsav [...]
 * Compares both saves before restoring board and piece commands for menu and undo checks.
 */
public final class CheckRegionScenarios {
 static Map<String,GamePiece> pieces(Command c) {
  var result=new LinkedHashMap<String,GamePiece>();
  collect(c,result);return result;
 }
 static void collect(Command c,Map<String,GamePiece> result) {
  if(c instanceof AddPiece a) {
   var p=a.getTarget();if(result.put(p.getId(),p)!=null)throw new AssertionError("Duplicate ID");
  }
  for(var s:c.getSubCommands())collect(s,result);
 }
 static String[] tokens(String value) {
  var d=new SequenceEncoder.Decoder(value,'\t');
  var l=new ArrayList<String>();while(d.hasMoreTokens())l.add(d.nextToken());return l.toArray(String[]::new);
 }
 static int compare(GamePiece before,GamePiece after) {
  String bt=before.getType(),bs=before.getState(),at=after.getType(),as=after.getState();int added=0;
  for(int n=0;n<1500;n++) {
   if(bt.equals(at)&&bs.equals(as))return added;
   var btype=tokens(bt);var bstate=tokens(bs);var atype=tokens(at);var astate=tokens(as);
   if(atype[0].startsWith("hideCmd;Region shortcuts only on playing map;")) {
    for(int i=0;i<17;i++){
     atype=tokens(at);astate=tokens(as);
     if(!astate[0].isEmpty())throw new AssertionError("Stateful addition");
     at=atype[1];as=astate[1];added++;
    }
    continue;
   }
   if(btype.length!=2||bstate.length!=2||atype.length!=2||astate.length!=2
      ||!btype[0].equals(atype[0])||!bstate[0].equals(astate[0]))throw new AssertionError("Original type/state changed: "+before.getId());
   bt=btype[1];bs=bstate[1];at=atype[1];as=astate[1];
  }
  throw new AssertionError("Trait chain too long");
 }
 // Restore the saved boards and counters without opening the side-selection dialog.
 // Executing the entire saved command would also run startup macros and prompts.
 static void restore(Command c) {
  if (c instanceof VASSAL.build.module.map.BoardPicker.SetBoards) {
   c.execute();
   return;
  }
  if (c instanceof AddPiece a) new AddPiece(a.getTarget(), a.getState()).execute();
  for (var child : c.getSubCommands()) restore(child);
 }
 static List<KeyCommand> actions(GamePiece piece) {
  var commands = (KeyCommand[]) piece.getProperty(VASSAL.counters.Properties.KEY_COMMANDS);
  return Arrays.stream(commands).filter(k -> k.getNamedKeyStroke() != null && String.valueOf(k.getNamedKeyStroke().getName())
      .startsWith("RU_Region_")).toList();
 }
 static Command dispatch(List<GamePiece> selected, KeyCommand action) {
  var buffer = KeyBuffer.getBuffer();
  buffer.clear();
  selected.forEach(buffer::add);
  try {
   return buffer.keyCommand(action.getKeyStroke());
  } finally {
   buffer.clear();
  }
 }
 static void checkMenu(GameModule module, Collection<GamePiece> pieces) {
  var groups = new LinkedHashMap<Object,List<GamePiece>>();
  var spaces = new LinkedHashMap<Object,List<GamePiece>>();
  for (var p : pieces) {
   var location = p.getProperty("LocationName");
   if ("Y".equals(p.getProperty("Space")) && "".equals(p.getProperty("BasicName")))
    spaces.computeIfAbsent(location, x -> new ArrayList<>()).add(p);
   if (!p.getType().contains("RU_Region_")) continue;
   boolean playing = ("Europe".equals(p.getProperty("CurrentZone")) || "Near East".equals(p.getProperty("CurrentZone")))
       && "Map".equals(p.getProperty("CurrentMap"));
   if (playing != !actions(p).isEmpty()) throw new AssertionError("Unexpected menu at " + location);
   if (playing) groups.computeIfAbsent(location, x -> new ArrayList<>()).add(p);
  }
  var exercised = new HashSet<String>();
  boolean stackChecked = false;
  boolean outsideChecked = false;
  for (var entry : groups.entrySet()) {
   var location = entry.getKey();
   var units = entry.getValue();
   if (spaces.getOrDefault(location, List.of()).size() != 1)
    throw new AssertionError("Ambiguous target at " + location);
   var unit = units.get(0);
   var popup = VASSAL.build.module.map.MenuDisplayer.createPopup(unit, true);
   var submenu = Arrays.stream(popup.getComponents()).filter(c -> c instanceof javax.swing.JMenu menu
       && "Управление регионом".equals(menu.getText())).map(javax.swing.JMenu.class::cast).findFirst().orElseThrow();
   var keys = actions(unit);
   if (Arrays.stream(submenu.getMenuComponents()).filter(java.awt.Component::isEnabled).count() != keys.stream().filter(KeyCommand::isEnabled).count()) throw new AssertionError("Missing items at " + location);
   for (var action : keys) {
    var name = action.getNamedKeyStroke().getName();
    if (!action.isEnabled() || name.equals("RU_Region_9")) continue;
    boolean stack = units.size() > 1 && !stackChecked && name.equals("RU_Region_6");
    boolean outside = "Near East".equals(unit.getProperty("CurrentZone")) && !outsideChecked && name.equals("RU_Region_6");
    if (exercised.contains(name) && !stack && !outside) continue;
    var old = new HashSet<>(module.getGameState().getAllPieces());
    var command = dispatch(units, action);
    var created = module.getGameState().getAllPieces().stream().filter(p -> !old.contains(p) && !(p instanceof VASSAL.counters.Stack)).toList();
    if (created.size() != 1 || !location.equals(created.get(0).getProperty("LocationName")))
     throw new AssertionError(location + " " + action.getName() + " placed " + created.size());
    exercised.add(name);
    stackChecked |= stack;
    outsideChecked |= outside;
    if (name.equals("RU_Region_6") && !exercised.contains("RU_Region_9")) {
     var delete = keys.stream().filter(k -> k.getNamedKeyStroke().getName().equals("RU_Region_9")).findFirst().orElseThrow();
     var remove = dispatch(units, delete);
     if (module.getGameState().getAllPieces().contains(created.get(0)))
      throw new AssertionError("Marker survived deletion");
     for (var p : old) {
      if (!(p instanceof VASSAL.counters.Stack) && !module.getGameState().getAllPieces().contains(p)
          && !location.equals(p.getProperty("LocationName"))) throw new AssertionError("Deleted outside " + location);
     }
     remove.getUndoCommand().execute();
     exercised.add("RU_Region_9");
    }
    command.getUndoCommand().execute();
   }
  }
  if (exercised.size() != 10 || !stackChecked || !outsideChecked)
   throw new AssertionError("Incomplete coverage " + exercised + " stack=" + stackChecked + " Near East=" + outsideChecked);
  System.out.println("Regions checked: " + groups.size() + ", all ten actions, stack, reserves and Near East");
 }
 public static void main(String[] args) throws Exception {
  Thread.currentThread().setUncaughtExceptionHandler((thread, error) -> { error.printStackTrace(); System.exit(1); });
  if(args.length < 3 || args.length % 2 != 1)
   throw new IllegalArgumentException("module.vmod original.vsav updated.vsav [...]");
  // Use the player's native menu manager, whose constructor is private.
  var ctor=Class.forName("VASSAL.launch.Player$PlayerMenuManager").getDeclaredConstructor();ctor.setAccessible(true);ctor.newInstance();
  var m=new GameModule(new DataArchive(args[0]));GameModule.init(m);
  for(int i=1;i<args.length;i+=2){
   var before=pieces(m.getGameState().decodeSavedGame(new java.io.File(args[i])));
   var decoded=m.getGameState().decodeSavedGame(new java.io.File(args[i+1]));var after=pieces(decoded);
   if(!before.keySet().equals(after.keySet()))throw new AssertionError("IDs changed");
   int units=0;
   for(var id:before.keySet()){
    int count=compare(before.get(id),after.get(id));if(count!=0){if(count!=17)throw new AssertionError();units++;}
   }
   m.setRefreshingSemaphore(true);
   restore(decoded);
   m.setRefreshingSemaphore(false);
   m.getIndexManager().rebuild();
   checkMenu(m,after.values());
   for (var p : after.values()) {
    if (p.getMap()!=null) p.getMap().removePiece(p);
    m.getGameState().removePiece(p);
   }
   System.out.println(args[i]+": native engine accepted "+before.size()+" pieces; "+units+" units updated; all IDs/types/states retained");
  }
  System.exit(0);
 }
}
