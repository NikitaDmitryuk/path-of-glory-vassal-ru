package pogru;

import VASSAL.build.GameModule;
import VASSAL.build.module.PlayerHand;
import VASSAL.build.module.PlayerRoster;
import VASSAL.build.module.map.DrawPile;
import VASSAL.build.module.properties.MutableProperty;
import VASSAL.build.module.Chatter;
import VASSAL.command.Command;
import VASSAL.counters.Deck;
import VASSAL.counters.GamePiece;
import VASSAL.tools.NamedKeyStroke;

import javax.swing.*;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;

/** Only the local forward button/hotkey calls next(). Restores and replays use SetTurn. */
public class TurnTracker extends VASSAL.build.module.turn.TurnTracker {
    private static final String LIMIT = "RuHandSize";
    private static final String LAST = "RuLastDraw";
    private static final String SOLO = "Solitaire";
    private boolean busy;

    private enum Side {
        AP("Allied Powers", "Антанта"), CP("Central Powers", "Центральные державы");

        final String map;
        final String label;

        Side(String map, String label) {
            this.map = map;
            this.label = label;
        }

        String ready() { return "RuReady" + name(); }

        List<GamePiece> cards() {
            List<GamePiece> result = new ArrayList<>();
            for (GamePiece piece : module().getGameState().getAllPieces()) {
                if (piece.getMap() != null && map.equals(piece.getMap().getMapName())
                        && "Y".equals(piece.getProperty("Card"))) {
                    result.add(piece);
                }
            }
            return result;
        }

        int target(int limit) {
            // In the historical setup CP has already played Guns of August.
            return this == CP && turn() == 1 && "1".equals(module().getProperty("Variant"))
                    ? limit - 1 : limit;
        }

        int draw(int limit) {
            int before = cards().size();
            int missing = target(limit) - before;
            if (missing <= 0) return 0;
            Deck deck = DrawPile.findDrawPile(name() + " Deck").getDeck();
            Deck discard = DrawPile.findDrawPile(name() + " Discard").getDeck();
            var drawKey = new NamedKeyStroke("Draw" + name()).getKeyStroke();
            for (int i = 0; i < missing; i++) {
                if (deck.getPieceCount() == 0) {
                    if (discard.getPieceCount() == 0) break;
                    module().sendAndLog(discard.sendToDeck());
                    if (deck.getPieceCount() == 0) break;
                }
                // The native deck shuffles on every draw. Do not touch the LW or TW piles.
                GamePiece card = deck.getOrderedPieces().get(0);
                module().sendAndLog(card.keyEvent(drawKey));
                if (card.getMap() == null || !map.equals(card.getMap().getMapName())) break;
            }
            int added = cards().size() - before;
            report(label + " — получено карт: " + added + ". В руке: " + (before + added)
                    + (added < missing ? ". Добор остановлен, проверьте колоду и сброс." : "."));
            return added;
        }
    }

    private static GameModule module() { return GameModule.getGameModule(); }

    private static MutableProperty property(String key) {
        return module().getMutableProperty(key);
    }

    private static int value(String key) {
        return Integer.parseInt(property(key).getPropertyValue());
    }

    private static void set(String key, int number) {
        if (value(key) != number) {
            module().sendAndLog(property(key).setPropertyValue(Integer.toString(number)));
        }
    }

    private static int turn() { return value("Turn"); }

    private static void report(String text) {
        Command message = new Chatter.DisplayText(module().getChatter(), "* " + text);
        message.execute();
        module().sendAndLog(message);
    }

    @Override
    public void addTo(VASSAL.build.Buildable parent) {
        super.addTo(parent);
        for (PlayerHand hand : module().getAllDescendantComponentsOf(PlayerHand.class)) {
            for (Side side : Side.values()) {
                if (side.map.equals(hand.getMapName())) {
                    JButton button = new JButton("Добрать до полной руки");
                    button.addActionListener(event -> refill(side));
                    hand.getToolBar().add(button);
                    JButton oneOps = new JButton("Автоматическая операция (1 ОО)");
                    oneOps.setToolTipText("Отметить автоматическую операцию на маркере раунда действий без розыгрыша карты");
                    oneOps.addActionListener(event -> takeOneOps(side));
                    hand.getToolBar().add(oneOps);
                }
            }
        }
    }

    private void takeOneOps(Side side) {
        if (!owns(side)) return;
        String markerSide = side == Side.AP ? "AP" : "CP";
        if (!markerSide.equals(property("ActiveSide").getPropertyValue())) {
            JOptionPane.showMessageDialog(launch, "Сейчас действует другая сторона.");
            return;
        }

        // Normally the active-side switch refreshes *_AR_Match. Consecutive
        // actions by one side (e.g. solo play) do not switch sides, so use the
        // side's next Action Round and refresh the match pointer ourselves.
        int action = value(markerSide + "_AR");
        set(markerSide + "_AR_Match", action);
        GamePiece marker = module().getGameState().getAllPieces().stream()
                .filter(piece -> "Y".equals(piece.getProperty("Action")))
                .filter(piece -> markerSide.equals(piece.getProperty("Side")))
                .filter(piece -> Integer.toString(action).equals(String.valueOf(piece.getProperty("ActionN"))))
                .findFirst().orElse(null);
        if (marker == null) {
            JOptionPane.showMessageDialog(launch, "Не найден маркер текущего раунда действий.");
            return;
        }

        // The upstream automation normally resets these counters when ActiveSide
        // changes. In a one-sided test, consecutive action rounds can belong to
        // the same side, so reset them for this marker's new ActionN explicitly.
        set("GrandFleetEligible", 0);
        set("OpsPlayed", 0);
        set("SudBonusUsed", 0);
        set("ActivatedOps", 0);

        Command command = marker.keyEvent(new NamedKeyStroke(65, 130).getKeyStroke());
        if (command != null) module().sendAndLog(command);
    }

    private static boolean owns(Side side) {
        String player = PlayerRoster.getMySide();
        return SOLO.equals(player) || side.map.equals(player);
    }

    private static boolean ready(int current) {
        return value(Side.AP.ready()) == current || value(Side.CP.ready()) == current;
    }

    private static JComboBox<Integer> limitBox(int current) {
        var limit = new JComboBox<>(new Integer[]{7, 8});
        limit.setSelectedItem(value(LIMIT));
        limit.setEnabled(!ready(current));
        return limit;
    }

    private static void grouped(Runnable action) {
        module().pauseLogging();
        try {
            action.run();
        }
        finally {
            module().sendAndLog(module().resumeLogging());
        }
    }

    private void refill(Side side) {
        if (busy || !owns(side) || ready(turn())) return;
        busy = true;
        try {
            int current = turn();
            var limit = limitBox(current);
            Object[] prompt = {side.label + ". В руке карт: " + side.cards().size(), "Размер руки в партии", limit};
            if (JOptionPane.showConfirmDialog(launch, prompt, "Добрать до полной руки",
                    JOptionPane.OK_CANCEL_OPTION, JOptionPane.PLAIN_MESSAGE) != JOptionPane.OK_OPTION
                    || !owns(side) || turn() != current || ready(current)) return;
            grouped(() -> {
                set(LIMIT, (Integer) limit.getSelectedItem());
                side.draw(value(LIMIT));
            });
        }
        finally {
            busy = false;
        }
    }

    @Override
    protected void next() {
        if (busy || (!owns(Side.AP) && !owns(Side.CP))) return;
        int current = turn();
        if (current >= 20 || current < value(LAST)) {
            super.next();
            return;
        }
        busy = true;
        try {
            var limit = limitBox(current);
            var prompt = new JPanel();
            prompt.setLayout(new BoxLayout(prompt, BoxLayout.Y_AXIS));
            prompt.add(new JLabel("Размер руки в партии"));
            prompt.add(limit);
            var choices = new LinkedHashMap<GamePiece, JCheckBox>();
            List<Side> owners = new ArrayList<>();
            for (Side side : Side.values()) {
                if (!owns(side) || value(side.ready()) == current) continue;
                owners.add(side);
                prompt.add(new JLabel(side.label + " — отметьте боевые карты для сброса или оставьте все"));
                for (GamePiece card : side.cards()) {
                    if ("Y".equals(card.getProperty("CC"))) {
                        var box = new JCheckBox(String.valueOf(card.getLocalizedProperty("BasicName")));
                        choices.put(card, box);
                        prompt.add(box);
                    }
                }
            }
            if (owners.isEmpty() && !(value(Side.AP.ready()) == current && value(Side.CP.ready()) == current)) {
                JOptionPane.showMessageDialog(launch, "Ожидается подтверждение другой стороны.");
                return;
            }
            if (JOptionPane.showConfirmDialog(launch, prompt, "Сброс и добор карт перед следующим ходом",
                    JOptionPane.OK_CANCEL_OPTION, JOptionPane.PLAIN_MESSAGE) != JOptionPane.OK_OPTION
                    || current != turn() || !owners.stream().allMatch(TurnTracker::owns)) return;
            if (ready(current) && value(LIMIT) != (Integer) limit.getSelectedItem()) {
                JOptionPane.showMessageDialog(launch, "Размер руки изменился. Подтвердите переход ещё раз.");
                return;
            }
            grouped(() -> {
                set(LIMIT, (Integer) limit.getSelectedItem());
                for (var entry : choices.entrySet()) {
                    if (entry.getValue().isSelected()) {
                        module().sendAndLog(entry.getKey().keyEvent(new NamedKeyStroke("ToDiscard").getKeyStroke()));
                    }
                }
                for (Side side : owners) set(side.ready(), current);
                if (!module().getPlayerRoster().isMultiPlayer()) {
                    // A local one-sided game has no opponent who can confirm. Leave
                    // that side's hand intact and let the forward action finish the turn.
                    for (Side side : Side.values()) {
                        if (!owners.contains(side)) set(side.ready(), current);
                    }
                }
                if (value(Side.AP.ready()) != current || value(Side.CP.ready()) != current) {
                    report("Выбор подтверждён. Второй игрок должен нажать кнопку следующего хода.");
                    return;
                }
                super.next();
                super.save();
                if (turn() == current + 1) {
                    for (Side side : Side.values()) side.draw(value(LIMIT));
                    set(LAST, turn());
                }
                for (Side side : Side.values()) set(side.ready(), 0);
            });
        }
        finally {
            busy = false;
        }
    }
}
