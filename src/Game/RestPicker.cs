using Godot;

namespace STS2AIAgent.Game;

internal static partial class GameStateService
{
    // Only a visible single-choice group with two separate, labelled actions.
    // Ordinary confirmation dialogs and arbitrary modal controls stay manual.
    private static bool TryRestPicker(BridgeFrame frame, Control modal)
    {
        if (!modal.IsVisibleInTree() || modal.IsQueuedForDeletion()) return false;
        var panels = modal.GetChildren().OfType<Panel>().Where(p => p.IsVisibleInTree()).ToArray();
        if (panels.Length != 1) return false;
        var panel = panels[0];
        var buttons = panel.GetChildren().OfType<Button>()
            .Where(b => b.IsVisibleInTree() && !b.IsQueuedForDeletion()).ToArray();
        var choices = buttons.Where(b => b.ToggleMode).ToArray();
        if (choices.Length is < 2 or > 32 || buttons.Length != choices.Length + 2
            || choices[0].ButtonGroup == null || choices.Any(b => b.ButtonGroup != choices[0].ButtonGroup)
            || choices.Count(b => b.ButtonPressed) > 1
            || buttons.Any(b => string.IsNullOrWhiteSpace(b.Text) || b.Text.Length > 96)
            || buttons.Select(b => b.Text).Distinct().Count() != buttons.Length) return false;
        var labels = panel.GetChildren().OfType<Label>()
            .Where(l => l.IsVisibleInTree() && !string.IsNullOrWhiteSpace(l.Text)).ToArray();
        if (labels.Length is < 1 or > 4) return false;
        frame.screen = "REST_PICKER";
        frame.Identities.Add(modal);
        frame.raw = new()
        {
            ["decision"] = "rest_picker",
            ["prompt"] = labels.Select(l => l.Text).ToArray(),
            ["buttons"] = buttons.Select(b => new { label = b.Text, choice = b.ToggleMode,
                selected = b.ToggleMode && b.ButtonPressed, disabled = b.Disabled }).ToArray()
        };
        foreach (var button in buttons)
        {
            frame.Identities.Add(button);
            if (button.Disabled || button.ToggleMode && button.ButtonPressed) continue;
            string label = button.Text;
            bool choose = button.ToggleMode;
            frame.Add("rest_picker", "rest_picker", new { label, choose }, activate: () =>
            {
                if (!ReferenceEquals(GetOpenModal(), modal) || !GodotObject.IsInstanceValid(button)
                    || !button.IsVisibleInTree() || button.IsQueuedForDeletion() || button.Disabled
                    || button.Text != label || button.ToggleMode != choose || button.GetParent() != panel
                    || choose && button.ButtonPressed) return false;
                if (choose) button.ButtonPressed = true;
                button.EmitSignal(BaseButton.SignalName.Pressed);
                return true;
            });
        }
        frame.reason = frame.options.Count == 0 ? "manual_modal_required" : "decision_available";
        return true;
    }
}
