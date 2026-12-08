import { useEffect, useId, useRef, useState } from 'react';
import { Check, ChevronDown, type LucideIcon } from 'lucide-react';

export interface HeaderDropdownItem {
  id: string;
  label: string;
  description?: string;
  icon?: LucideIcon;
  active?: boolean;
  badge?: string | number;
  onSelect: () => void;
}

interface HeaderDropdownMenuProps {
  label: string;
  icon?: LucideIcon;
  items: HeaderDropdownItem[];
  active?: boolean;
  activeHint?: string;
  variant?: 'nav' | 'primary' | 'subtle';
  align?: 'start' | 'end';
  badge?: string | number;
}

/** Compact header dropdown button with click-outside, Escape, and RTL-aware popover alignment. */
export default function HeaderDropdownMenu({
  label,
  icon: Icon,
  items,
  active = false,
  activeHint,
  variant = 'nav',
  align = 'start',
  badge,
}: HeaderDropdownMenuProps) {
  const [open, setOpen] = useState(false);
  const containerRef = useRef<HTMLDivElement | null>(null);
  const triggerRef = useRef<HTMLButtonElement | null>(null);
  const menuId = useId();

  useEffect(() => {
    if (!open) return;

    const handlePointerDown = (event: PointerEvent) => {
      if (containerRef.current && !containerRef.current.contains(event.target as Node)) {
        setOpen(false);
      }
    };

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        setOpen(false);
        triggerRef.current?.focus();
      }
    };

    document.addEventListener('pointerdown', handlePointerDown);
    document.addEventListener('keydown', handleKeyDown);
    return () => {
      document.removeEventListener('pointerdown', handlePointerDown);
      document.removeEventListener('keydown', handleKeyDown);
    };
  }, [open]);

  if (items.length === 0) return null;

  return (
    <div
      ref={containerRef}
      className={`header-dropdown ${open ? 'header-dropdown--open' : ''}`}
    >
      <button
        ref={triggerRef}
        type="button"
        className={`header-dropdown-trigger header-dropdown-trigger--${variant} ${active ? 'header-dropdown-trigger--active' : ''}`}
        aria-haspopup="menu"
        aria-expanded={open}
        aria-controls={menuId}
        onClick={() => setOpen((current) => !current)}
      >
        {Icon && <Icon size={15} className="header-dropdown-icon" aria-hidden="true" />}
        <span className="header-dropdown-label">
          {label}
          {activeHint && <span className="header-dropdown-hint">· {activeHint}</span>}
        </span>
        {badge !== undefined && badge !== 0 && badge !== '' && (
          <span className="header-dropdown-badge">{badge}</span>
        )}
        <ChevronDown size={14} className="header-dropdown-chevron" aria-hidden="true" />
      </button>

      {open && (
        <div
          id={menuId}
          role="menu"
          className={`header-dropdown-menu header-dropdown-menu--${align}`}
        >
          {items.map((item) => {
            const ItemIcon = item.icon;
            return (
              <button
                key={item.id}
                type="button"
                role="menuitem"
                aria-current={item.active ? 'page' : undefined}
                className={`header-dropdown-item ${item.active ? 'header-dropdown-item--active' : ''}`}
                onClick={() => {
                  setOpen(false);
                  item.onSelect();
                }}
              >
                {ItemIcon && <ItemIcon size={16} className="header-dropdown-item-icon" aria-hidden="true" />}
                <span className="header-dropdown-item-copy">
                  <span className="header-dropdown-item-title">{item.label}</span>
                  {item.description && (
                    <span className="header-dropdown-item-desc">{item.description}</span>
                  )}
                </span>
                {item.badge !== undefined && item.badge !== 0 && item.badge !== '' && (
                  <span className="header-dropdown-item-badge">{item.badge}</span>
                )}
                {item.active && <Check size={14} className="header-dropdown-item-check" aria-hidden="true" />}
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}
