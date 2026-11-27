import React from 'react';

import { isStatKey, type StatKeyName } from './statMeta';

interface IconProps { size?: number; className?: string }

const Svg: React.FC<IconProps & { children: React.ReactNode }> = ({ size = 16, className, children }) => (
  <svg
    className={className ? `game-icon ${className}` : 'game-icon'}
    width={size}
    height={size}
    viewBox="0 0 24 24"
    fill="none"
    stroke="currentColor"
    strokeWidth={1.75}
    strokeLinecap="round"
    strokeLinejoin="round"
    aria-hidden="true"
    focusable="false"
  >
    {children}
  </svg>
);

export const DumbbellIcon: React.FC<IconProps> = (p) => (
  <Svg {...p}><path d="M6.5 6.5v11M17.5 6.5v11M3.5 9v6M20.5 9v6M6.5 12h11" /></Svg>
);
export const HeartIcon: React.FC<IconProps> = (p) => (
  <Svg {...p}><path d="M12 20s-7-4.4-7-10a4 4 0 0 1 7-2.6A4 4 0 0 1 19 10c0 5.6-7 10-7 10z" /></Svg>
);
export const BookIcon: React.FC<IconProps> = (p) => (
  <Svg {...p}><path d="M4 5.5A1.5 1.5 0 0 1 5.5 4H11v15H5.5A1.5 1.5 0 0 0 4 20.5zM20 5.5A1.5 1.5 0 0 0 18.5 4H13v15h5.5a1.5 1.5 0 0 1 1.5 1.5z" /></Svg>
);
export const ShieldIcon: React.FC<IconProps> = (p) => (
  <Svg {...p}><path d="M12 3l7 3v5c0 5-3 8.5-7 10-4-1.5-7-5-7-10V6z" /></Svg>
);
export const CoinIcon: React.FC<IconProps> = (p) => (
  <Svg {...p}><circle cx="12" cy="12" r="8.5" /><path d="M12 7.5v9M9.5 10a2.5 1.8 0 0 1 2.5-1.5c1.4 0 2.5.8 2.5 1.8S13.4 12 12 12s-2.5.7-2.5 1.7 1.1 1.8 2.5 1.8a2.5 1.8 0 0 0 2.5-1.5" /></Svg>
);
export const PeopleIcon: React.FC<IconProps> = (p) => (
  <Svg {...p}><circle cx="9" cy="8" r="3" /><path d="M3.5 19c0-3 2.5-5 5.5-5s5.5 2 5.5 5" /><circle cx="17" cy="9" r="2.4" /><path d="M16.5 14.2c2.6 0 4 1.7 4 4.3" /></Svg>
);
export const CheckIcon: React.FC<IconProps> = (p) => (<Svg {...p}><path d="M5 12.5l4.5 4.5L19 7.5" /></Svg>);
export const CrossIcon: React.FC<IconProps> = (p) => (<Svg {...p}><path d="M6 6l12 12M18 6L6 18" /></Svg>);
export const DashIcon: React.FC<IconProps> = (p) => (<Svg {...p}><path d="M6 12h12" /></Svg>);
export const FlameIcon: React.FC<IconProps> = (p) => (
  <Svg {...p}><path d="M12 3c1 3.5 5 5.5 5 10a5 5 0 0 1-10 0c0-2 1-3.2 2-4 .2 1.4.8 2 1.6 2.2C10 8.5 10.5 5.5 12 3z" /></Svg>
);
export const StarIcon: React.FC<IconProps> = (p) => (
  <Svg {...p}><path d="M12 3.5l2.6 5.4 5.9.8-4.3 4.1 1 5.9L12 16.9 6.8 19.7l1-5.9L3.5 9.7l5.9-.8z" /></Svg>
);
export const SwordIcon: React.FC<IconProps> = (p) => (
  <Svg {...p}><path d="M14.5 4.5H20v5.5L10 20l-3-3zM7 17l-3 3M5.5 13.5l5 5M9 15l-2-2" /></Svg>
);
export const DiamondIcon: React.FC<IconProps> = (p) => (<Svg {...p}><path d="M12 3l8 9-8 9-8-9z" /></Svg>);
export const PauseIcon: React.FC<IconProps> = (p) => (<Svg {...p}><path d="M9 5v14M15 5v14" /></Svg>);
export const PlayIcon: React.FC<IconProps> = (p) => (<Svg {...p}><path d="M7 5l12 7-12 7z" /></Svg>);
export const WarningIcon: React.FC<IconProps> = (p) => (
  <Svg {...p}><path d="M12 4l9 16H3z" /><path d="M12 10v4.5M12 17.2v.1" /></Svg>
);
export const ScrollIcon: React.FC<IconProps> = (p) => (
  <Svg {...p}><path d="M7 4h11a2 2 0 0 1 2 2v1H9M7 4a2 2 0 0 0-2 2v11a3 3 0 0 0 3 3h9a3 3 0 0 0 3-3V7M9 10h7M9 14h5" /></Svg>
);

const STAT_ICONS: Record<StatKeyName, React.FC<IconProps>> = {
  str: DumbbellIcon, vit: HeartIcon, int: BookIcon, wil: ShieldIcon, wlt: CoinIcon, cha: PeopleIcon,
};

export const StatIcon: React.FC<{ stat: string; size?: number; className?: string }> = ({ stat, size, className }) => {
  const Icon = isStatKey(stat) ? STAT_ICONS[stat] : DiamondIcon;
  return <Icon size={size} className={className} />;
};
