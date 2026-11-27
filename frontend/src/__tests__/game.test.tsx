import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, screen, waitFor, within } from '@testing-library/react';
import { renderWithProviders } from './utils/renderWithProviders';
import { GameProvider } from '../components/game/GameProvider';
import { GameHud } from '../components/game/GameHud';
import { GameVoiceSetting } from '../components/game/GameVoiceSetting';
import { StatRadar } from '../components/game/StatRadar';
import { render } from '@testing-library/react';
import type { GameStatus } from '../types/game';

const baseStatus: GameStatus = {
  awakened_on: '2026-11-26',
  level: 3,
  rank: 'Initiate',
  total_xp: 412,
  xp_into_level: 129,
  xp_to_next: 520,
  hp: 74,
  max_hp: 110,
  penalty_zone: { active: false, since: null, recovery_progress: 0, recovery_goal: 3 },
  stats: [
    { key: 'str', name: 'Strength', level: 2, xp: 60, xp_into_level: 35, xp_to_next: 65 },
    { key: 'wil', name: 'Will', level: 1, xp: 10, xp_into_level: 10, xp_to_next: 25 },
  ],
  today: { day: '2026-11-26', xp_gained: 45, hp_change: -4, quests_due: 5, quests_done: 3, daily_clear: false },
  pending_level_ups: [],
  new_titles: [],
  titles: [{ key: 'first_quest', name: 'First Quest', earned_at: '2026-11-26' }],
  mentor_game_voice: true,
};

const quests = {
  day: '2026-11-26',
  daily: [{
    instance_id: 1, commitment_id: 2, title: 'Gym', kind: 'habit', stat: 'str',
    xp_reward: 13, hp_penalty: 8, xp_penalty: 5, status: 'pending', due_time: '07:00', streak: 4,
  }],
  bosses: [{ goal_id: 9, title: 'Ship v2', stat: 'wlt', progress: 40, due_date: '2026-12-20', xp_reward: 150 }],
  weekly_boss: { week: '2026-W48', done: 12, due: 20, target_pct: 80, xp_reward: 100, defeated: false },
  recovery_quest: null,
};

interface Call { method: string; path: string; body?: unknown; headers: Headers }

function mockGameApi(opts: {
  status?: Partial<GameStatus>;
  breakdowns?: unknown[];
  sideQuests?: unknown[];
} = {}) {
  const calls: Call[] = [];
  let status: GameStatus = { ...baseStatus, ...opts.status };
  vi.stubGlobal('fetch', vi.fn(async (input: string, init?: RequestInit) => {
    const url = new URL(String(input), 'http://localhost');
    const method = (init?.method || 'GET').toUpperCase();
    const body = init?.body ? JSON.parse(String(init.body)) : undefined;
    calls.push({ method, path: url.pathname + url.search, body, headers: new Headers(init?.headers) });
    const json = (data: unknown) => new Response(JSON.stringify(data), { status: 200, headers: { 'Content-Type': 'application/json' } });
    const path = url.pathname;
    if (method === 'GET' && path === '/api/game/status') return json(status);
    if (method === 'GET' && path === '/api/game/quests') return json(quests);
    if (method === 'GET' && path === '/api/game/log') {
      return json([
        { id: 2, at: '2026-11-26T08:00:00', game_day: '2026-11-26', reason: 'Gym done', source_type: 'instance', stat: 'str', xp_delta: 13, hp_delta: 2 },
        { id: 1, at: '2026-11-25T08:00:00', game_day: '2026-11-25', reason: 'Missed: Read', source_type: 'instance', stat: 'int', xp_delta: -5, hp_delta: -8 },
      ]);
    }
    if (method === 'GET' && path === '/api/game/breakdowns') return json(opts.breakdowns ?? []);
    if (method === 'GET' && path === '/api/game/side-quests') return json(opts.sideQuests ?? []);
    if (method === 'POST' && path === '/api/game/breakdowns') {
      status = { ...status, hp: status.hp - 15 };
      return json({ breakdown: { id: 5, source: 'user', status: 'active' }, status });
    }
    if (method === 'POST' && path === '/api/game/ack') {
      status = { ...status, pending_level_ups: [], new_titles: [] };
      return json({ ok: true });
    }
    return json({ ok: true });
  }));
  return calls;
}

const renderHud = (notify = vi.fn()) =>
  renderWithProviders(<GameProvider notify={notify}><GameHud /></GameProvider>);

beforeEach(() => { vi.useRealTimers(); });
afterEach(async () => {
  cleanup();
  // useBackClose flushes history on a timer after a dialog closes; let it run before teardown.
  await new Promise((resolve) => setTimeout(resolve, 60));
  vi.unstubAllGlobals();
});

describe('game HUD', () => {
  it('shows the level and slim XP / HP bars', async () => {
    mockGameApi();
    renderHud();
    const hud = await screen.findByRole('button', { name: /Status window\. Level 3/ });
    expect(hud).toHaveTextContent('Lv 3');
    const xp = within(hud).getByLabelText('XP') as HTMLProgressElement;
    const hp = within(hud).getByLabelText('HP') as HTMLProgressElement;
    expect([xp.value, xp.max]).toEqual([129, 520]);
    expect([hp.value, hp.max]).toEqual([74, 110]);
    expect(hp).not.toHaveClass('is-low');
  });

  it('turns the HP bar red under 30% and pulses in the penalty zone', async () => {
    mockGameApi({ status: { hp: 20, penalty_zone: { active: true, since: '2026-11-26', recovery_progress: 1, recovery_goal: 3 } } });
    renderHud();
    const hud = await screen.findByRole('button', { name: /Penalty zone active/ });
    const hp = within(hud).getByLabelText('HP');
    expect(hp).toHaveClass('is-low');
    expect(hp).toHaveClass('is-pulsing');
  });

  it('renders nothing when the game api is unavailable', async () => {
    vi.stubGlobal('fetch', vi.fn(async () => new Response('nope', { status: 500 })));
    renderHud();
    await new Promise((r) => setTimeout(r, 20));
    expect(screen.queryByRole('button', { name: /Status window/ })).toBeNull();
  });

  it('refreshes when a game:refresh event fires', async () => {
    const calls = mockGameApi();
    renderHud();
    await screen.findByRole('button', { name: /Status window/ });
    const before = calls.filter((c) => c.path === '/api/game/status').length;
    window.dispatchEvent(new Event('game:refresh'));
    await waitFor(() => expect(calls.filter((c) => c.path === '/api/game/status').length).toBe(before + 1));
  });
});

describe('status window', () => {
  const openWindow = async () => {
    fireEvent.click(await screen.findByRole('button', { name: /Status window\. Level/ }));
    return screen.findByRole('dialog', { name: 'Status window' });
  };

  it('shows status, then the quest board and the log through tabs', async () => {
    mockGameApi({ status: { penalty_zone: { active: true, since: 'x', recovery_progress: 1, recovery_goal: 3 }, hp: 20 } });
    renderHud();
    const dialog = await openWindow();
    expect(within(dialog).getByText('Recovery 1/3', { exact: false })).toBeInTheDocument();
    expect(within(dialog).getByText('Strength')).toBeInTheDocument();
    expect(within(dialog).getByText('First Quest')).toBeInTheDocument();
    expect(within(dialog).getByText('129 / 520')).toBeInTheDocument();

    fireEvent.click(within(dialog).getByRole('tab', { name: 'Quests' }));
    expect(await within(dialog).findByText('Gym')).toBeInTheDocument();
    expect(within(dialog).getByText('+13 XP')).toBeInTheDocument();
    expect(within(dialog).getByText(/−8 HP, −5 XP if missed/)).toBeInTheDocument();
    expect(within(dialog).getByText('Ship v2')).toBeInTheDocument();
    expect(within(dialog).getByText(/12 \/ 20/)).toBeInTheDocument();

    fireEvent.click(within(dialog).getByRole('tab', { name: 'Log' }));
    expect(await within(dialog).findByText('Gym done')).toBeInTheDocument();
    expect(within(dialog).getByText('+13 XP')).toHaveClass('is-gain');
    expect(within(dialog).getByText('−5 XP')).toHaveClass('is-loss');
  });

  it('logs a breakdown with the note and intensity and updates the HUD', async () => {
    const calls = mockGameApi();
    const notify = vi.fn();
    renderHud(notify);
    const dialog = await openWindow();
    fireEvent.click(within(dialog).getByRole('button', { name: 'Log a breakdown' }));
    fireEvent.change(within(dialog).getByLabelText('Note (optional)'), { target: { value: 'Rough night' } });
    fireEvent.click(within(dialog).getByRole('radio', { name: /3/ }));
    fireEvent.click(within(dialog).getByRole('button', { name: 'Log it' }));

    await waitFor(() => expect(calls.some((c) => c.method === 'POST' && c.path === '/api/game/breakdowns')).toBe(true));
    const post = calls.find((c) => c.method === 'POST' && c.path === '/api/game/breakdowns')!;
    expect(post.body).toEqual({ note: 'Rough night', intensity: 3 });
    expect(post.headers.get('X-Mentor-Request')).toBe('1');
    await waitFor(() => expect(notify).toHaveBeenCalledWith(expect.stringContaining('Breakdown logged'), 'success'));
    expect(within(dialog).getByText('59 / 110')).toBeInTheDocument();
  });

  it('dismisses a mentor-detected breakdown and answers side quests', async () => {
    const calls = mockGameApi({
      breakdowns: [
        { id: 7, game_day: '2026-11-26', source: 'mentor', intensity: 2, note: 'Overwhelmed', status: 'active', created_at: 'x' },
        { id: 8, game_day: '2026-11-25', source: 'user', intensity: 1, note: 'mine', status: 'active', created_at: 'x' },
      ],
      sideQuests: [
        { id: 3, title: 'Helped a neighbour', stat: 'cha', xp: 8, status: 'pending', created_at: 'x' },
        { id: 4, title: 'Cleaned desk', stat: 'wil', xp: 8, status: 'pending', created_at: 'x' },
      ],
    });
    renderHud();
    const dialog = await openWindow();
    expect(await within(dialog).findByText('Overwhelmed')).toBeInTheDocument();
    expect(within(dialog).queryByText('mine')).toBeNull();

    fireEvent.click(within(dialog).getByRole('button', { name: 'Not a breakdown' }));
    await waitFor(() => expect(calls.some((c) => c.method === 'DELETE' && c.path === '/api/game/breakdowns/7')).toBe(true));
    await waitFor(() => expect(within(dialog).queryByText('Overwhelmed')).toBeNull());

    fireEvent.click(within(dialog).getByRole('button', { name: 'Confirm side quest Helped a neighbour' }));
    fireEvent.click(within(dialog).getByRole('button', { name: 'Reject side quest Cleaned desk' }));
    await waitFor(() => {
      expect(calls.some((c) => c.method === 'POST' && c.path === '/api/game/side-quests/3/confirm')).toBe(true);
      expect(calls.some((c) => c.method === 'DELETE' && c.path === '/api/game/side-quests/4')).toBe(true);
    });
  });
});

describe('level-up overlay', () => {
  it('shows the level and rank, then acks the level and new titles', async () => {
    const calls = mockGameApi({
      status: {
        level: 4,
        rank: 'Initiate',
        pending_level_ups: [{ level: 3, rank: 'Initiate', at: 'x' }, { level: 4, rank: 'Initiate', at: 'y' }],
        new_titles: [{ key: 'first_quest', name: 'First Quest', earned_at: 'x' }],
      },
    });
    const notify = vi.fn();
    renderHud(notify);
    const overlay = await screen.findByRole('dialog', { name: /Level up/ });
    expect(overlay).toHaveTextContent('Lv 4');
    expect(overlay).toHaveTextContent('Initiate');
    await waitFor(() => expect(notify).toHaveBeenCalledWith('New title: First Quest', 'success'));

    fireEvent.click(within(overlay).getByRole('button', { name: 'Continue' }));
    await waitFor(() => expect(calls.some((c) => c.path === '/api/game/ack')).toBe(true));
    expect(calls.find((c) => c.path === '/api/game/ack')!.body).toEqual({ level: 4, titles: ['first_quest'] });
    await waitFor(() => expect(screen.queryByRole('dialog', { name: /Level up/ })).toBeNull());
  });

  it('acks new titles on their own when there is no level-up', async () => {
    const calls = mockGameApi({ status: { new_titles: [{ key: 'honest_voice', name: 'Honest Voice', earned_at: 'x' }] } });
    const notify = vi.fn();
    renderHud(notify);
    await waitFor(() => expect(calls.some((c) => c.path === '/api/game/ack')).toBe(true));
    expect(calls.find((c) => c.path === '/api/game/ack')!.body).toEqual({ level: 3, titles: ['honest_voice'] });
    expect(notify).toHaveBeenCalledWith('New title: Honest Voice', 'success');
    expect(screen.queryByRole('dialog', { name: /Level up/ })).toBeNull();
  });
});

describe('game voice setting', () => {
  it('posts the preference when toggled', async () => {
    const calls = mockGameApi();
    renderWithProviders(<GameVoiceSetting />);
    const toggle = await screen.findByRole('switch', { name: 'Mentor speaks in game mode' });
    await waitFor(() => expect(toggle).toHaveAttribute('aria-checked', 'true'));
    fireEvent.click(toggle);
    await waitFor(() => expect(calls.some((c) => c.path === '/api/game/preferences')).toBe(true));
    expect(calls.find((c) => c.path === '/api/game/preferences')!.body).toEqual({ mentor_game_voice: false });
  });
});

describe('stat radar', () => {
  it('draws six vertices and lists every stat level in its label', () => {
    const { container } = render(<StatRadar stats={baseStatus.stats} />);
    expect(container.querySelectorAll('circle.game-radar-vertex')).toHaveLength(6);
    const chart = screen.getByRole('img');
    const label = chart.getAttribute('aria-label') ?? '';
    expect(label).toContain('Strength level 2');
    expect(label).toContain('Will level 1');
    expect(label).toContain('Vitality level 1');
    expect(label).toContain('Charisma level 1');
  });
});

describe('status window redesign', () => {
  const openTab = async (name: string) => {
    fireEvent.click(await screen.findByRole('button', { name: /Status window\. Level/ }));
    const dialog = await screen.findByRole('dialog', { name: 'Status window' });
    fireEvent.click(within(dialog).getByRole('tab', { name }));
    return dialog;
  };

  it('shows a boss bar that drains as progress rises', async () => {
    mockGameApi();
    renderHud();
    const dialog = await openTab('Quests');
    expect(await within(dialog).findByText('60% HP left')).toBeInTheDocument();
    const bar = within(dialog).getByLabelText('Ship v2 boss HP') as HTMLProgressElement;
    expect([bar.value, bar.max]).toEqual([60, 100]);
  });

  it('groups log entries under day headings', async () => {
    mockGameApi();
    renderHud();
    const dialog = await openTab('Log');
    expect(await within(dialog).findByRole('heading', { name: 'Today' })).toBeInTheDocument();
    expect(within(dialog).getByRole('heading', { name: 'Yesterday' })).toBeInTheDocument();
    const today = within(dialog).getByRole('heading', { name: 'Today' }).closest('section') as HTMLElement;
    expect(within(today).getByText('Gym done')).toBeInTheDocument();
    expect(within(today).queryByText('Missed: Read')).toBeNull();
  });
});
