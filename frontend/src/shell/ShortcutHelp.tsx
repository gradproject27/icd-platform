import type { NavItem } from "./navigation";
import { Dialog } from "./Dialog";

export function ShortcutHelp({ items, onClose }: { items: NavItem[]; onClose: () => void }) {
  return (
    <Dialog title="Keyboard shortcuts" onClose={onClose} className="shortcuts">
      <dl>
        <div><dt><kbd>Ctrl</kbd> <kbd>K</kbd></dt><dd>Search and commands</dd></div>
        <div><dt><kbd>Ctrl</kbd> <kbd>J</kbd></dt><dd>AI Copilot</dd></div>
        <div><dt><kbd>?</kbd></dt><dd>This list</dd></div>
        {items.map((item) => (
          <div key={item.to}>
            <dt><kbd>G</kbd> then <kbd>{item.key?.toUpperCase()}</kbd></dt>
            <dd>{item.label}</dd>
          </div>
        ))}
      </dl>
    </Dialog>
  );
}
