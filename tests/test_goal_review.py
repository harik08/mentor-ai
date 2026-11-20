import sqlite3
from fastapi import HTTPException
import pytest
from app.routers.goal_review_router import load_review, confirm_review


def test_goal_review_preserves_backlog_until_confirm_and_archives_reversibly(temp_db):
    ids = [temp_db.add_user_goal(12345, f'Goal {n}', 'Personal') for n in range(12)]
    review = load_review(temp_db.db_path)
    assert review['needs_review'] and len(review['goals']) == 12
    assert all(goal['status'] == 'active' for goal in temp_db.get_user_goals(12345))
    with pytest.raises(HTTPException):
        confirm_review(temp_db.db_path, [9999], review['version'])
    result = confirm_review(temp_db.db_path, ids[:3], review['version'])
    assert result['archived_count'] == 9
    assert len(temp_db.get_user_goals(12345)) == 12
    temp_db.update_user_goal(ids[-1], status='active')
    assert next(goal for goal in temp_db.get_user_goals(12345) if goal['id'] == ids[-1])['status'] == 'active'
    assert not load_review(temp_db.db_path)['needs_review']


def test_goal_review_rejects_stale_selection(temp_db):
    goal_id = temp_db.add_user_goal(12345, 'Original', 'Personal')
    review = load_review(temp_db.db_path)
    with sqlite3.connect(temp_db.db_path) as conn:
        conn.execute("UPDATE user_goals SET title='Changed' WHERE id=?", (goal_id,))
    with pytest.raises(HTTPException) as error:
        confirm_review(temp_db.db_path, [], review['version'])
    assert error.value.status_code == 409
    assert temp_db.get_user_goals(12345)[0]['status'] == 'active'
