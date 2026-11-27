/** Stat identity shared by the radar, tiles, chips and icons. */
export type StatKeyName = 'str' | 'vit' | 'int' | 'wil' | 'wlt' | 'cha';

/** Display order of the six stats everywhere (radar, tiles). */
export const STAT_ORDER: StatKeyName[] = ['str', 'vit', 'int', 'wil', 'wlt', 'cha'];

export const STAT_META: Record<StatKeyName, { abbr: string; name: string; colorClass: string }> = {
  str: { abbr: 'STR', name: 'Strength', colorClass: 'game-stat--str' },
  vit: { abbr: 'VIT', name: 'Vitality', colorClass: 'game-stat--vit' },
  int: { abbr: 'INT', name: 'Intellect', colorClass: 'game-stat--int' },
  wil: { abbr: 'WIL', name: 'Will', colorClass: 'game-stat--wil' },
  wlt: { abbr: 'WLT', name: 'Wealth', colorClass: 'game-stat--wlt' },
  cha: { abbr: 'CHA', name: 'Charisma', colorClass: 'game-stat--cha' },
};

export const isStatKey = (key: string): key is StatKeyName => Object.prototype.hasOwnProperty.call(STAT_META, key);

export const statAbbr = (key: string | null | undefined): string =>
  key ? (isStatKey(key) ? STAT_META[key].abbr : key.toUpperCase().slice(0, 3)) : '';

export const statColorClass = (key: string | null | undefined): string =>
  key && isStatKey(key) ? STAT_META[key].colorClass : 'game-stat--none';
