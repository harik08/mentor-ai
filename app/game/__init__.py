"""
app/game — the leveling (RPG) system. See docs/GAME_DESIGN.md.

Public entry points for other modules (mentor integration, hooks):
  sync:    sync_instance, sync_goal, daily_tick, safe_sync_instances, safe_sync_goal
  service: get_status, get_quests, get_log, prompt_summary, log_breakdown,
           dismiss_breakdown, create_side_quest, confirm_side_quest, reject_side_quest
"""
