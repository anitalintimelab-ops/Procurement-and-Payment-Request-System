"""Draft/review regressions use only temporary CSVs and fake GitHub data."""
import ast
import io
import tempfile
import unittest

import pandas as pd

from approval_state import normalize_approval_statuses
from request_persistence import (
    apply_database_changes, capture_database_baseline, database_changes, guard_database_rows,
)
from test_request_save_reload import PAGES, PageHarness, PageRerun, PageStop
from test_request_rejection import reject, seed_stage


class BaselineTests(unittest.TestCase):
    def sample(self):
        return pd.DataFrame([{
            "單號": "RAW-REVIEW", "狀態": "待簽核", "專案負責人": "Reviewer",
            "初審人": "Reviewer", "初審時間": "2026-11-30 10:59",
            "駁回原因": "", "複審人": "", "複審時間": "", "總金額": "1234",
        }])

    def test_normalization_is_not_an_edit_but_real_rejection_compares_raw_status(self):
        raw = self.sample()
        shown = capture_database_baseline(normalize_approval_statuses(raw), source=raw)
        self.assertEqual(shown.at[0, "狀態"], "待複審")
        self.assertEqual(database_changes(shown), {})
        guard_database_rows(shown, ["RAW-REVIEW"])
        shown.loc[0, ["狀態", "駁回原因", "複審人"]] = ["已駁回", "測試退回", "Finance"]
        merged = apply_database_changes(raw, database_changes(shown))
        self.assertEqual(merged.at[0, "狀態"], "已駁回")
        self.assertEqual(merged.at[0, "初審時間"], raw.at[0, "初審時間"])

    def test_unrelated_edit_does_not_publish_display_normalization(self):
        raw = self.sample()
        shown = capture_database_baseline(normalize_approval_statuses(raw), source=raw)
        shown.loc[0, "駁回原因"] = "備註"
        changes = database_changes(shown)
        self.assertEqual(set(changes["RAW-REVIEW"]["fields"]), {"駁回原因"})
        self.assertEqual(apply_database_changes(raw, changes).at[0, "狀態"], "待簽核")

    def test_real_concurrent_review_edit_still_conflicts(self):
        raw = self.sample()
        shown = capture_database_baseline(normalize_approval_statuses(raw), source=raw)
        guard_database_rows(shown, ["RAW-REVIEW"])
        shown.loc[0, ["狀態", "駁回原因"]] = ["已駁回", "退回"]
        for column, value in (("狀態", "已核准"), ("專案負責人", "Other"), ("總金額", "9999")):
            with self.subTest(column=column):
                remote = raw.copy()
                remote.loc[0, column] = value
                with self.assertRaisesRegex(ValueError, "其他操作更新"):
                    apply_database_changes(remote, database_changes(shown))


class DraftRejectionTests(unittest.TestCase):
    key = "20260115-07"

    def both_pages(self, scenario):
        for page in PAGES:
            with self.subTest(page=page.name), tempfile.TemporaryDirectory() as folder:
                scenario(PageHarness(page, folder))

    def seed_history(self, h, status="已存檔未提交"):
        h.seed.loc[0, ["狀態", "初審人", "初審時間", "駁回原因"]] = [
            status, "Charles", "2026-11-30 10:59", "取消匯款費",
        ]
        h.seed.to_csv(h.path, index=False, encoding="utf-8-sig")
        h.publish()

    def modes(self, h):
        return ("single", "batch", "mobile") if h.path.name == "database.csv" else ("single", "batch")

    def test_reported_draft_stays_draft_and_old_rejection_buttons_do_not_write(self):
        def scenario(h):
            self.seed_history(h)
            for mode in self.modes(h):
                for stage in ("EXE", "CFO"):
                    before = h.remote.copy()
                    reject(h, mode=mode, sign_type=stage)
                    self.assertEqual(h.row()["狀態"], "已存檔未提交")
                    self.assertEqual(h.row()["初審時間"], "2026-11-30 10:59")
                    self.assertEqual(h.remote, before)
                    self.assertEqual(h.github.published, 0)
            self.assertEqual(h.notifications, [])
            self.assertEqual(h.errors, [])
        self.both_pages(scenario)

    def test_genuine_pending_legacy_row_can_be_rejected_and_survives_reload(self):
        def scenario(h):
            for mode in self.modes(h):
                self.seed_history(h, status="待簽核")
                reject(h, mode=mode, sign_type="CFO")
                self.assertEqual(h.row()["狀態"], "已駁回")
                self.assertEqual(h.row()["駁回原因"], h.env["reason"])
                h.seed.to_csv(h.path, index=False, encoding="utf-8-sig")
                h.state.clear()
                self.assertEqual(h.row()["狀態"], "已駁回")
            self.assertEqual(h.errors, [])
            self.assertEqual(h.notifications, [])
        self.both_pages(scenario)

    def test_display_amount_formatting_does_not_create_a_rejection_conflict(self):
        def scenario(h):
            for amount in ("341460.0", "$341,460"):
                h.seed.at[0, "總金額"] = amount
                self.seed_history(h, status="待複審")
                reject(h, sign_type="CFO")
                self.assertEqual(h.row()["狀態"], "已駁回")
                frame, error = h.env["_read_database_chunks"](str(h.path), {}, "test/repo", "main")
                self.assertEqual(error, "")
                self.assertEqual(frame.set_index("單號").at[self.key, "總金額"], amount)
            self.assertEqual(h.errors, [])
        self.both_pages(scenario)

    def test_submit_draft_or_resubmit_rejection_starts_new_executive_stage(self):
        def scenario(h):
            for status in ("已存檔未提交", "已駁回"):
                self.seed_history(h, status)
                h.env["curr_name"] = "Charles"
                h.submit()
                self.assertEqual(h.row()["狀態"], "待簽核")
                for column in ("初審人", "初審時間", "複審人", "複審時間"):
                    self.assertEqual(h.row()[column], "")
                reject(h)
                self.assertEqual(h.row()["狀態"], "已駁回")
            self.assertEqual(h.errors, [])
        self.both_pages(scenario)

    def test_mobile_submit_clears_previous_review_before_starting_new_round(self):
        with tempfile.TemporaryDirectory() as folder:
            h = PageHarness(PAGES[0], folder)
            self.seed_history(h)
            h.env.update(mobile_id=self.key, mobile_i=0, mobile_can_edit=True,
                         mobile_r=dict(h.row()), curr_name="Charles")
            handler = next(n for n in ast.walk(h.tree) if isinstance(n, ast.If)
                           and ast.unparse(n.test).startswith("st.button('📤 提交'"))
            try:
                exec(compile(ast.Module(body=[handler], type_ignores=[]), "mobile_submit", "exec"), h.env)
            except PageRerun:
                pass
            self.assertEqual(h.row()["狀態"], "待簽核")
            self.assertEqual(h.row()["初審人"], "")
            self.assertEqual(len(h.notifications), 1)

    def test_old_repair_ids_can_be_resubmitted_without_skipping_executive(self):
        def scenario(h):
            h.env.update(curr_name="Charles", get_taiwan_time=lambda: "2026-11-30 12:00")
            for key in ("20261103-01", "20261106-01"):
                h.seed.at[0, "單號"] = key
                self.seed_history(h, "已駁回")
                self.assertTrue(h.env["submit_request"](key))
                saved = h.env["load_data"]().set_index("單號").loc[key]
                self.assertEqual(saved["狀態"], "待簽核")
                self.assertEqual(saved["初審人"], "")
        self.both_pages(scenario)

    def mutate_cloud(self, h, fields):
        for name, data in list(h.remote.items()):
            if ".part-" not in name:
                continue
            frame = pd.read_csv(io.BytesIO(data), dtype=str).fillna("")
            for column, value in fields.items():
                frame.loc[frame["單號"].eq(self.key), column] = value
            h.remote[name] = frame.to_csv(index=False).encode("utf-8-sig")

    def test_rejection_forces_latest_cloud_stage_even_if_local_unchanged(self):
        def scenario(h):
            for mode in self.modes(h):
                seed_stage(h, "CFO")
                h.row()  # Prime the local cache; remote changes independently.
                self.mutate_cloud(h, {"狀態": "已核准"})
                before = h.remote.copy()
                published = h.github.published
                reject(h, mode=mode, sign_type="CFO")
                self.assertEqual(h.remote, before)
                self.assertEqual(h.github.published, published)
                self.assertEqual(h.row()["狀態"], "已核准")
        self.both_pages(scenario)

    def test_stale_submission_button_cannot_reset_an_approved_request(self):
        def scenario(h):
            self.seed_history(h)
            h.env["curr_name"] = "Charles"
            h.row()
            self.mutate_cloud(h, {"狀態": "已核准", "複審人": "Charles"})
            before = h.remote.copy()
            h.submit()
            self.assertEqual(h.remote, before)
            self.assertEqual(h.github.published, 0)
            self.assertEqual(h.row()["狀態"], "已核准")
            self.assertEqual(h.notifications, [])
        self.both_pages(scenario)

    def test_submission_race_preserves_changed_amount_and_does_not_notify(self):
        def scenario(h):
            self.seed_history(h)
            h.env["curr_name"] = "Charles"
            sync = h.env["sync_to_github_core"]
            def race(*args, **kwargs):
                self.mutate_cloud(h, {"總金額": "123"})
                return sync(*args, **kwargs)
            h.env["sync_to_github_core"] = race
            with self.assertRaises(PageStop):
                h.submit()
            self.assertEqual(h.github.published, 0)
            self.assertEqual(h.messages, [])
            self.assertEqual(h.notifications, [])
            self.assertIn("其他操作更新", h.errors[-1])
        self.both_pages(scenario)

    def test_submission_failure_does_not_send_notification_or_success(self):
        def scenario(h):
            self.seed_history(h)
            h.env["curr_name"] = "Charles"
            h.github.post = lambda *a, **kw: h.github.response(403)
            with self.assertRaises(PageStop):
                h.submit()
            self.assertEqual(h.notifications, [])
            self.assertEqual(h.messages, [])
            self.assertEqual(h.row()["狀態"], "已存檔未提交")
        self.both_pages(scenario)

    def test_submission_owner_and_active_status_are_checked_against_latest_row(self):
        def scenario(h):
            self.seed_history(h)
            submit = h.env["submit_request"]
            h.env.update(curr_name="Other", is_active=True)
            self.assertFalse(submit(self.key))
            h.env.update(curr_name="Charles", is_active=False)
            self.assertFalse(submit(self.key))
            self.assertEqual(h.github.published, 0)
            self.assertEqual(h.notifications, [])
        self.both_pages(scenario)

    def test_concurrent_amount_or_owner_change_between_read_and_save_blocks_rejection(self):
        def scenario(h):
            sync = h.env["sync_to_github_core"]
            for column, value in (("總金額", "123"), ("專案負責人", "Other")):
                seed_stage(h, "EXE")
                def race(*args, **kwargs):
                    self.mutate_cloud(h, {column: value})
                    return sync(*args, **kwargs)
                h.env["sync_to_github_core"] = race
                with self.assertRaises(PageStop):
                    reject(h)
                self.assertEqual(h.github.published, 0)
                self.assertEqual(h.messages, [])
                self.assertIn("其他操作更新", h.errors[-1])
                h.env["sync_to_github_core"] = sync
        self.both_pages(scenario)

    def test_blank_reason_wrong_owner_inactive_and_wrong_stage_never_publish(self):
        def scenario(h):
            h.env.update(curr_name="Charles", CFO_NAME="Charles", is_active=True)
            reject_request = h.env["reject_requests"]
            self.assertEqual(reject_request([self.key], "EXE", "  "), 0)
            h.env["curr_name"] = "Other"
            self.assertEqual(reject_request([self.key], "EXE", "退回"), 0)
            h.env.update(curr_name="Charles", is_active=False)
            self.assertEqual(reject_request([self.key], "EXE", "退回"), 0)
            h.env["is_active"] = True
            self.assertEqual(reject_request([self.key], "CFO", "退回"), 0)
            self.assertEqual(h.github.published, 0)
        self.both_pages(scenario)
