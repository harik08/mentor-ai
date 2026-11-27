import React, { useCallback, useEffect, useState } from 'react';
import { Modal } from '../ui/Modal';
import { GameBar } from './GameBar';
import { HP_LOW_RATIO } from './GameHud';
import { LevelEmblem } from './LevelEmblem';
import { StatRadar } from './StatRadar';
import { GoalsTab } from './GoalsTab';
import {
  CheckIcon, CrossIcon, DashIcon, DiamondIcon, FlameIcon, ScrollIcon, StarIcon, StatIcon, SwordIcon,
  WarningIcon,
} from './GameIcons';
import { STAT_ORDER, statAbbr, statColorClass } from './statMeta';
import { getErrorMessage } from '../../utils/apiClient';
import {
  confirmSideQuest, dismissBreakdown, getBreakdowns, getGameLog, getGameQuests, getSideQuests,
  logBreakdown, rejectSideQuest, requestGameRefresh,
} from '../../utils/gameApi';
import type {
  Breakdown, GameQuests, GameStat, GameStatus, GameTitle, LedgerEntry, QuestStatus, SideQuest,
} from '../../types/game';

type Tab = 'status' | 'quests' | 'goals' | 'log';
type Notify = (text: string, kind?: 'error' | 'success' | 'info') => void;

export interface StatusWindowProps {
  status: GameStatus;
  onClose: () => void;
  onStatus: (status: GameStatus) => void;
  onNotify?: Notify;
}

const TABS: { id: Tab; label: string }[] = [
  { id: 'status', label: 'Status' },
  { id: 'quests', label: 'Quests' },
  { id: 'goals', label: 'Goals' },
  { id: 'log', label: 'Log' },
];

const signed = (n: number) => (n > 0 ? `+${n}` : n < 0 ? `−${Math.abs(n)}` : '0');
const tone = (n: number) => (n > 0 ? 'is-gain' : n < 0 ? 'is-loss' : 'is-zero');

const QUEST_STATUS_LABEL: Record<QuestStatus, string> = {
  pending: 'Open', done: 'Done', skipped: 'Rested', missed: 'Missed', unknown: 'Open',
};

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const WEEKDAYS = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
const DAY_MS = 86_400_000;

/** Parse a YYYY-MM-DD (or ISO timestamp) into a local-midnight Date; null when unparseable. */
const parseDay = (value: string | null | undefined): Date | null => {
  const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(value ?? '');
  return m ? new Date(Number(m[1]), Number(m[2]) - 1, Number(m[3])) : null;
};
const dayMonth = (d: Date) => `${d.getDate()} ${MONTHS[d.getMonth()]}`;
const formatLongDate = (value: string) => {
  const d = parseDay(value);
  return d ? `${dayMonth(d)} ${d.getFullYear()}` : value;
};
const dayDiff = (a: Date, b: Date) => Math.round((a.getTime() - b.getTime()) / DAY_MS);

const dayHeading = (gameDay: string, today: string | undefined): string => {
  const day = parseDay(gameDay);
  const base = parseDay(today);
  if (!day) return gameDay;
  if (base) {
    const diff = dayDiff(base, day);
    if (diff === 0) return 'Today';
    if (diff === 1) return 'Yesterday';
  }
  return `${WEEKDAYS[day.getDay()]} ${dayMonth(day)}`;
};

const dueLabel = (dueDate: string): string => {
  const due = parseDay(dueDate);
  if (!due) return `due ${dueDate}`;
  const now = new Date();
  const left = dayDiff(due, new Date(now.getFullYear(), now.getMonth(), now.getDate()));
  if (left < 0) return `due ${dayMonth(due)} · overdue`;
  if (left === 0) return `due ${dayMonth(due)} · due today`;
  return `due ${dayMonth(due)} · ${left} ${left === 1 ? 'day' : 'days'} left`;
};

const timeOf = (at: string): string => /[T ](\d{2}:\d{2})/.exec(at)?.[1] ?? '';

// goal_done is a defeated boss; these all show as gold reward nodes in the log.
const REWARD_SOURCE = /goal_done|boss|weekly|milestone|title|clear|recovery/i;

const newestTitle = (titles: GameTitle[]): GameTitle | null =>
  titles.reduce<GameTitle | null>((best, t) => (!best || t.earned_at >= best.earned_at ? t : best), null);

const StatChip: React.FC<{ stat: string | null | undefined }> = ({ stat }) => (
  stat ? (
    <span className={`game-statchip ${statColorClass(stat)}`}>
      <StatIcon stat={stat} size={12} />{statAbbr(stat)}
    </span>
  ) : null
);

const SectionHead: React.FC<{ icon?: React.ReactNode; title: string; counter?: string }> = ({ icon, title, counter }) => (
  <div className="game-section-head">
    <h3 className="game-section-title">{icon}{title}</h3>
    {counter && <span className="game-section-counter">{counter}</span>}
  </div>
);

export const StatusWindow: React.FC<StatusWindowProps> = ({ status, onClose, onStatus, onNotify }) => {
  const [tab, setTab] = useState<Tab>('status');
  // Reload tab data whenever the numbers behind it move.
  const version = `${status.total_xp}:${status.hp}:${status.today?.quests_done}`;

  return (
    <Modal isOpen onClose={onClose} size="md" ariaLabel="Status window">
      <div className="game-window">
        <span className="game-window-corners" aria-hidden="true" />
        <header className="game-window-header">
          <div className="game-window-heading">
            <span className="game-window-kicker"><DiamondIcon size={12} />System</span>
            <h2 className="game-window-title">Status</h2>
          </div>
          <button type="button" className="game-icon-btn" onClick={onClose} aria-label="Close status window">
            <CrossIcon size={16} />
          </button>
        </header>

        <div className="game-tabs" role="tablist" aria-label="Status window sections">
          {TABS.map((item) => (
            <button
              key={item.id}
              type="button"
              role="tab"
              id={`game-tab-${item.id}`}
              aria-selected={tab === item.id}
              aria-controls="game-tabpanel"
              className={`game-tab ${tab === item.id ? 'is-active' : ''}`}
              onClick={() => setTab(item.id)}
            >
              {item.label}
            </button>
          ))}
        </div>

        <div className="game-window-body" role="tabpanel" id="game-tabpanel" aria-labelledby={`game-tab-${tab}`}>
          {tab === 'status' && <StatusTab status={status} version={version} onStatus={onStatus} onNotify={onNotify} />}
          {tab === 'quests' && <QuestsTab status={status} version={version} />}
          {tab === 'goals' && <GoalsTab version={version} onNotify={onNotify} />}
          {tab === 'log' && <LogTab status={status} version={version} />}
        </div>
      </div>
    </Modal>
  );
};

/* ───────────────────────── Status tab ───────────────────────── */

const StatTile: React.FC<{ stat: GameStat }> = ({ stat }) => (
  <li className={`game-tile ${statColorClass(stat.key)}`}>
    <div className="game-tile-head">
      <StatIcon stat={stat.key} size={16} className="game-tile-icon" />
      <span className="game-tile-abbr">{statAbbr(stat.key)}</span>
    </div>
    <span className="game-tile-name">{stat.name}</span>
    <span className="game-tile-level">Lv {stat.level}</span>
    <GameBar kind="stat" stat={String(stat.key)} slim value={stat.xp_into_level} max={stat.xp_to_next} label={`${stat.name} progress`} />
  </li>
);

const sortedStats = (stats: GameStat[]): GameStat[] => {
  const rank = (key: string) => {
    const i = STAT_ORDER.indexOf(key as (typeof STAT_ORDER)[number]);
    return i < 0 ? STAT_ORDER.length : i;
  };
  return [...stats].sort((a, b) => rank(a.key) - rank(b.key));
};

const StatusTab: React.FC<{
  status: GameStatus; version: string; onStatus: (s: GameStatus) => void; onNotify?: Notify;
}> = ({ status, version, onStatus, onNotify }) => {
  const [mentorBreakdowns, setMentorBreakdowns] = useState<Breakdown[]>([]);
  const [sideQuests, setSideQuests] = useState<SideQuest[]>([]);
  const [formOpen, setFormOpen] = useState(false);
  const [note, setNote] = useState('');
  const [intensity, setIntensity] = useState(2);
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    const [breakdowns, quests] = await Promise.all([
      getBreakdowns(30).catch(() => [] as Breakdown[]),
      getSideQuests('pending').catch(() => [] as SideQuest[]),
    ]);
    setMentorBreakdowns(
      (Array.isArray(breakdowns) ? breakdowns : []).filter((b) => b.source === 'mentor' && b.status === 'active'),
    );
    setSideQuests(Array.isArray(quests) ? quests : []);
  }, []);

  useEffect(() => {
    // eslint-disable-next-line react-hooks/set-state-in-effect
    void load();
  }, [load, version]);

  const zone = status.penalty_zone;
  const lowHp = status.max_hp > 0 && status.hp / status.max_hp < HP_LOW_RATIO;
  const heroTitle = newestTitle(status.titles);
  // The newest title lives in the hero card; the Titles section lists the rest.
  const otherTitles = status.titles.filter((t) => t !== heroTitle);

  const submitBreakdown = async () => {
    if (busy) return;
    setBusy(true);
    try {
      const result = await logBreakdown(note.trim(), intensity);
      if (result?.status) onStatus(result.status);
      else requestGameRefresh();
      setFormOpen(false);
      setNote('');
      setIntensity(2);
      onNotify?.('Breakdown logged. Telling the truth counts.', 'success');
      void load();
    } catch (error) {
      onNotify?.(getErrorMessage(error, 'Could not log the breakdown.'), 'error');
    } finally {
      setBusy(false);
    }
  };

  const dismiss = async (item: Breakdown) => {
    try {
      await dismissBreakdown(item.id);
      setMentorBreakdowns((list) => list.filter((b) => b.id !== item.id));
      requestGameRefresh();
    } catch (error) {
      onNotify?.(getErrorMessage(error, 'Could not dismiss that.'), 'error');
    }
  };

  const answerSideQuest = async (quest: SideQuest, accept: boolean) => {
    try {
      if (accept) await confirmSideQuest(quest.id); else await rejectSideQuest(quest.id);
      setSideQuests((list) => list.filter((q) => q.id !== quest.id));
      if (accept) requestGameRefresh();
    } catch (error) {
      onNotify?.(getErrorMessage(error, 'Could not update that side quest.'), 'error');
    }
  };

  return (
    <div className="game-pane">
      <section className="game-panel game-hero">
        <LevelEmblem level={status.level} size="hero" />
        <div className="game-hero-info">
          <span className="game-hero-rank">{status.rank}</span>
          {heroTitle ? (
            <span className="game-hero-title"><StarIcon size={14} /><span>{heroTitle.name}</span></span>
          ) : (
            <span className="game-hero-title is-empty">No title yet</span>
          )}
          <span className="game-hero-meta">Awakened {formatLongDate(status.awakened_on)}</span>
          <span className="game-hero-meta">Total XP <b className="game-num">{status.total_xp}</b></span>
        </div>
      </section>

      <section className="game-panel game-gauges">
        <div className="game-gauge">
          <span className="game-gauge-chip game-gauge-chip--xp">XP</span>
          <GameBar kind="xp" ticks value={status.xp_into_level} max={status.xp_to_next} label="Experience" />
          <span className="game-gauge-read">{status.xp_into_level} / {status.xp_to_next}</span>
        </div>
        <div className="game-gauge">
          <span className="game-gauge-chip game-gauge-chip--hp">HP</span>
          <GameBar kind="hp" ticks value={status.hp} max={status.max_hp} label="Health" low={lowHp || zone?.active} pulsing={zone?.active} />
          <span className="game-gauge-read">{status.hp} / {status.max_hp}</span>
        </div>
      </section>

      {status.today && (
        <section className="game-today" aria-label="Today">
          <div className="game-today-cell">
            <span className="game-today-label">XP today</span>
            <span className={`game-today-value ${tone(status.today.xp_gained)}`}>{signed(status.today.xp_gained)}</span>
          </div>
          <div className="game-today-cell">
            <span className="game-today-label">HP today</span>
            <span className={`game-today-value ${tone(status.today.hp_change)}`}>{signed(status.today.hp_change)}</span>
          </div>
          <div className="game-today-cell">
            <span className="game-today-label">Quests</span>
            <span className="game-today-value">{status.today.quests_done} / {status.today.quests_due}</span>
          </div>
          {status.today.daily_clear && <span className="game-stamp">Daily clear</span>}
        </section>
      )}

      {zone?.active && (
        <section className="game-banner" role="status">
          <WarningIcon size={20} className="game-banner-icon" />
          <div className="game-banner-body">
            <strong>Penalty zone</strong>
            <span>Gains are halved until you recover. Recovery {zone.recovery_progress}/{zone.recovery_goal}: complete {zone.recovery_goal} quests to get back up.</span>
            <GameBar kind="xp" value={zone.recovery_progress} max={zone.recovery_goal} label="Recovery progress" />
          </div>
        </section>
      )}

      <section className="game-panel">
        <SectionHead title="Stats" />
        <div className="game-stats">
          <StatRadar stats={status.stats} />
          <ul className="game-tiles">
            {sortedStats(status.stats).map((stat) => <StatTile key={stat.key} stat={stat} />)}
          </ul>
        </div>
      </section>

      {sideQuests.length > 0 && (
        <section className="game-panel">
          <SectionHead title="Side quests" />
          <p className="game-hint">Mentor noticed these. They only count once you confirm.</p>
          <ul className="game-list">
            {sideQuests.map((quest) => (
              <li key={quest.id} className="game-card">
                <span className="game-card-main">
                  <span className="game-row-title">{quest.title}</span>
                  <span className="game-meta">
                    <span className="game-reward">+{quest.xp} XP</span>
                    <StatChip stat={quest.stat} />
                  </span>
                </span>
                <span className="game-row-actions">
                  <button type="button" className="game-btn" onClick={() => answerSideQuest(quest, true)} aria-label={`Confirm side quest ${quest.title}`}>Confirm</button>
                  <button type="button" className="game-btn game-btn--ghost" onClick={() => answerSideQuest(quest, false)} aria-label={`Reject side quest ${quest.title}`}>Reject</button>
                </span>
              </li>
            ))}
          </ul>
        </section>
      )}

      {mentorBreakdowns.length > 0 && (
        <section className="game-panel">
          <SectionHead title="Noticed by Mentor" />
          <ul className="game-list">
            {mentorBreakdowns.map((item) => (
              <li key={item.id} className="game-card game-card--notice">
                <span className="game-card-main">
                  <span className="game-row-title">Breakdown detected · {item.game_day}</span>
                  {item.note && <span className="game-row-sub">{item.note}</span>}
                </span>
                <button type="button" className="game-btn game-btn--ghost" onClick={() => dismiss(item)}>Not a breakdown</button>
              </li>
            ))}
          </ul>
        </section>
      )}

      {otherTitles.length > 0 && (
        <section className="game-panel">
          <SectionHead title="Titles" />
          <ul className="game-chips">
            {otherTitles.map((title) => (
              <li key={title.key} className="game-chip"><StarIcon size={13} /><span>{title.name}</span></li>
            ))}
          </ul>
        </section>
      )}

      <section className="game-panel">
        {!formOpen ? (
          <button type="button" className="game-btn game-btn--wide game-btn--danger" onClick={() => setFormOpen(true)}>Log a breakdown</button>
        ) : (
          <form
            className="game-form"
            onSubmit={(event) => { event.preventDefault(); void submitBreakdown(); }}
          >
            <h3 className="game-section-title">Log a breakdown</h3>
            <p className="game-hint">A rough day is not a failure. It costs some HP and earns a little Will for being honest.</p>
            <label className="game-label" htmlFor="game-breakdown-note">Note (optional)</label>
            <textarea
              id="game-breakdown-note"
              className="game-textarea"
              rows={3}
              value={note}
              maxLength={500}
              onChange={(event) => setNote(event.target.value)}
            />
            <div className="game-label" id="game-intensity-label">Intensity</div>
            <div className="game-segment" role="radiogroup" aria-labelledby="game-intensity-label">
              {[1, 2, 3].map((value) => (
                <button
                  key={value}
                  type="button"
                  role="radio"
                  aria-checked={intensity === value}
                  className={`game-segment-btn ${intensity === value ? 'is-active' : ''}`}
                  onClick={() => setIntensity(value)}
                >
                  {value === 1 ? '1 · Mild' : value === 2 ? '2 · Heavy' : '3 · Severe'}
                </button>
              ))}
            </div>
            <div className="game-form-actions">
              <button type="submit" className="game-btn" disabled={busy}>Log it</button>
              <button type="button" className="game-btn game-btn--ghost" onClick={() => setFormOpen(false)}>Cancel</button>
            </div>
          </form>
        )}
      </section>
    </div>
  );
};

/* ───────────────────────── Quests tab ───────────────────────── */

const QuestBox: React.FC<{ status: QuestStatus }> = ({ status }) => (
  <span className={`game-qbox game-qbox--${status}`} aria-hidden="true">
    {status === 'done' && <CheckIcon size={14} />}
    {status === 'skipped' && <DashIcon size={14} />}
    {status === 'missed' && <CrossIcon size={14} />}
  </span>
);

const QuestsTab: React.FC<{ status: GameStatus; version: string }> = ({ status, version }) => {
  const [quests, setQuests] = useState<GameQuests | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    let ignore = false;
    getGameQuests()
      .then((data) => { if (!ignore) { setQuests(data); setError(''); } })
      .catch((failure) => { if (!ignore) setError(getErrorMessage(failure, 'Could not load quests.')); });
    return () => { ignore = true; };
  }, [version]);

  if (error && !quests) return <p className="game-empty" role="alert">{error}</p>;
  if (!quests) return <p className="game-empty">Loading quests…</p>;

  const recovery = quests.recovery_quest;
  const weekly = quests.weekly_boss;
  const zone = status.penalty_zone;
  const daily = quests.daily ?? [];
  const bosses = quests.bosses ?? [];
  const cleared = daily.filter((q) => q.status === 'done').length;

  return (
    <div className="game-pane">
      {(recovery || zone?.active) && (
        <section className="game-banner">
          <WarningIcon size={20} className="game-banner-icon" />
          <div className="game-banner-body">
            <strong>{recovery?.title || 'Recovery quest'}</strong>
            <span>
              Complete {recovery?.goal ?? zone?.recovery_goal ?? 3} quests to leave the penalty zone
              {recovery?.xp_reward ? ` (+${recovery.xp_reward} XP, HP back to half)` : ''}.
            </span>
            <GameBar
              kind="xp"
              value={recovery?.progress ?? zone?.recovery_progress ?? 0}
              max={recovery?.goal ?? zone?.recovery_goal ?? 3}
              label="Recovery progress"
            />
          </div>
        </section>
      )}

      <section className="game-panel">
        <SectionHead title="Daily quests" counter={daily.length ? `${cleared} / ${daily.length} cleared` : undefined} />
        {daily.length === 0 ? (
          <p className="game-empty"><ScrollIcon size={22} />Nothing due today.</p>
        ) : (
          <ul className="game-list">
            {daily.map((quest) => (
              <li key={quest.instance_id} className={`game-card game-quest is-${quest.status} ${statColorClass(quest.stat)}`}>
                <QuestBox status={quest.status} />
                <span className="game-card-main">
                  <span className="game-row-title">{quest.title}</span>
                  <span className="game-meta">
                    <StatChip stat={quest.stat} />
                    <span className="game-reward">+{quest.xp_reward} XP</span>
                    {quest.status === 'pending' || quest.status === 'unknown' ? (
                      <span className="is-loss">{`−${quest.hp_penalty} HP, −${quest.xp_penalty} XP`} if missed</span>
                    ) : null}
                    {quest.due_time ? <span className="game-num">{quest.due_time}</span> : null}
                    {quest.streak >= 2 ? (
                      <span className="game-streak"><FlameIcon size={13} /><span>×{quest.streak}</span></span>
                    ) : null}
                  </span>
                </span>
                <span className={`game-status game-status--${quest.status}`}>{QUEST_STATUS_LABEL[quest.status] ?? quest.status}</span>
              </li>
            ))}
          </ul>
        )}
      </section>

      {weekly && (
        <section className={`game-panel game-weekly ${weekly.defeated ? 'is-defeated' : ''}`}>
          <div className="game-section-head">
            <span className="game-tag game-tag--weekly"><SwordIcon size={13} />Weekly boss</span>
            {weekly.defeated && <span className="game-stamp">Defeated</span>}
          </div>
          <div className="game-meter-head">
            <span>{weekly.defeated ? 'Target reached' : `Reach ${weekly.target_pct}% this week`}</span>
            <span className="game-weekly-read">
              <span className="game-num">{weekly.done} / {weekly.due}</span>
              <span className="game-reward">+{weekly.xp_reward} XP</span>
            </span>
          </div>
          <GameBar kind="xp" ticks value={weekly.done} max={weekly.due} label="Weekly boss progress" />
        </section>
      )}

      <section className="game-panel">
        <SectionHead title="Bosses" counter={bosses.length ? `${bosses.length} active` : undefined} />
        {bosses.length === 0 ? (
          <p className="game-empty"><SwordIcon size={22} />No active goals. Set a goal to face a boss.</p>
        ) : (
          <ul className="game-list">
            {bosses.map((boss) => {
              const left = Math.max(0, Math.min(100, 100 - Math.round(boss.progress)));
              return (
                <li key={boss.goal_id} className="game-card game-card--boss">
                  <span className="game-card-main">
                    <span className="game-boss-head">
                      <span className="game-tag game-tag--boss">Boss</span>
                      <span className="game-row-title">{boss.title}</span>
                    </span>
                    <GameBar kind="boss" ticks value={100 - boss.progress} max={100} label={`${boss.title} boss HP`} />
                    <span className="game-meta">
                      <span className="game-num game-boss-left">{left}% HP left</span>
                      <span className="game-reward">+{boss.xp_reward} XP</span>
                      <StatChip stat={boss.stat} />
                      {boss.due_date ? <span className="game-row-sub">{dueLabel(boss.due_date)}</span> : null}
                    </span>
                  </span>
                </li>
              );
            })}
          </ul>
        )}
      </section>
    </div>
  );
};

/* ───────────────────────── Log tab ───────────────────────── */

const LogTab: React.FC<{ status: GameStatus; version: string }> = ({ status, version }) => {
  const [entries, setEntries] = useState<LedgerEntry[] | null>(null);
  const [error, setError] = useState('');

  useEffect(() => {
    let ignore = false;
    getGameLog(50)
      .then((data) => { if (!ignore) { setEntries(Array.isArray(data) ? data : []); setError(''); } })
      .catch((failure) => { if (!ignore) setError(getErrorMessage(failure, 'Could not load the log.')); });
    return () => { ignore = true; };
  }, [version]);

  if (error && !entries) return <p className="game-empty" role="alert">{error}</p>;
  if (!entries) return <p className="game-empty">Loading log…</p>;
  if (!entries.length) return <p className="game-empty"><ScrollIcon size={22} />Nothing logged yet. Tick something off to earn your first XP.</p>;

  const groups = new Map<string, LedgerEntry[]>();
  entries.forEach((entry) => {
    const list = groups.get(entry.game_day);
    if (list) list.push(entry); else groups.set(entry.game_day, [entry]);
  });

  const nodeKind = (entry: LedgerEntry) =>
    REWARD_SOURCE.test(entry.source_type) ? 'reward' : entry.xp_delta < 0 || entry.hp_delta < 0 ? 'loss' : 'gain';

  return (
    <div className="game-log">
      {[...groups.entries()].map(([day, list]) => (
        <section key={day} className="game-log-day">
          <h3 className="game-log-heading">{dayHeading(day, status.today?.day)}</h3>
          <ul className="game-timeline">
            {list.map((entry) => (
              <li key={entry.id} className="game-log-row">
                <span className={`game-node game-node--${nodeKind(entry)}`} aria-hidden="true" />
                <span className="game-row-main">
                  <span className="game-row-title">{entry.reason}</span>
                  <span className="game-meta">
                    <StatChip stat={entry.stat} />
                    {timeOf(entry.at) && <span className="game-num game-row-sub">{timeOf(entry.at)}</span>}
                  </span>
                </span>
                <span className="game-deltas">
                  {entry.xp_delta !== 0 && <span className={tone(entry.xp_delta)}>{signed(entry.xp_delta)} XP</span>}
                  {entry.hp_delta !== 0 && <span className={tone(entry.hp_delta)}>{signed(entry.hp_delta)} HP</span>}
                </span>
              </li>
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
};
