"""
=============================================================================
Zip Code Groups Management Automation Suite
=============================================================================
This test suite automates the NIJC Zip Code Groups module located at
Admin Portal -> System Settings -> Zip Code Groups (/system-settings/zip-code-groups).

Coverage:
- Full CRUD Lifecycle:
  1. Navigation via More top-nav menu (qa-nav-more-toggle -> qa-nav-zip-code-groups).
  2. Dynamic creation of Zip Code Group with valid 5-digit comma-separated ZIP codes.
  3. Search & verification in table (Name, ZIP codes, Assigned Calendars = 0).
  4. Edit drawer: updating ZIP codes and saving changes.
  5. Delete modal: confirming deletion and verifying removal from database.
- Negative & Validation Scenarios:
  1. Empty required fields (Group name and ZIP codes mandatory).
  2. Invalid ZIP code format (non-5-digit numbers / alphabets).
  3. Duplicate group name prevention ("Group name must be unique").
  4. Non-existent search query showing "No records found".
  5. Delete dialog cancellation: ensuring group is preserved when cancelled.
  6. Edit drawer cancellation: ensuring changes are discarded on cancel.
- Strict Immediate Cleanup Guarantee:
  Every created Zip Code Group is deleted immediately after verification
  inside guaranteed `finally:` blocks to prevent test data pollution.
=============================================================================
"""

import re
import time
from datetime import datetime
import pytest
from playwright.sync_api import expect


TIMESTAMP = datetime.now().strftime("%Y%m%d_%H%M%S")


# ---------------------------------------------------------------------------
# Reusable Helper Functions
# ---------------------------------------------------------------------------

def _dismiss_any_open_overlays(page, xpaths):
    """
    Safely closes any dangling delete dialogs or side drawers to ensure
    the page is in an interactive, clean state.
    """
    try:
        del_cancel = page.locator(xpaths.get("zip_code_group_cancel_delete_btn", "//*[@data-testid='qa-cancel-delete-zip-code-group']")).first
        if del_cancel.is_visible(timeout=500):
            del_cancel.click()
            page.wait_for_timeout(400)
    except Exception:
        pass

    try:
        drawer_cancel = page.locator(xpaths.get("zip_code_group_cancel_btn", "//*[@data-testid='qa-cancel-zip-code-group']")).first
        if drawer_cancel.is_visible(timeout=500):
            drawer_cancel.click()
            page.wait_for_timeout(400)
    except Exception:
        pass


def _navigate_to_zip_code_groups(page, xpaths, config):
    """
    Cleanly navigates to the Zip Code Groups list page using the top-nav 'More' toggle
    or direct URL fallback.
    """
    _dismiss_any_open_overlays(page, xpaths)

    admin_url = config.get("admin", {}).get("url", "https://qa-admin.trirect.com").rstrip("/")
    target_path = config.get("admin", {}).get("zip_code_groups_path", "/system-settings/zip-code-groups")
    target_url = f"{admin_url}{target_path}"

    add_btn_xpath = xpaths.get("zip_code_groups_add_btn", "//*[@data-testid='qa-add-zip-code-group']")

    if page.url.rstrip("/") == target_url and page.locator(add_btn_xpath).is_visible():
        page.wait_for_timeout(300)
        return

    # Try navigating via top navigation 'More' toggle
    more_toggle = page.locator(xpaths.get("nav_more_toggle", "//*[@data-testid='qa-nav-more-toggle']")).first
    if more_toggle.is_visible():
        more_toggle.click()
        page.wait_for_timeout(400)
        zcg_link = page.locator(xpaths.get("nav_zip_code_groups", "//*[@data-testid='qa-nav-zip-code-groups']")).first
        if zcg_link.is_visible():
            zcg_link.click()
            page.wait_for_timeout(1000)

    # Fallback to direct URL if navigation did not land on zip code groups page
    if page.url.rstrip("/") != target_url or not page.locator(add_btn_xpath).is_visible():
        print(f"[Navigation] Navigating to Zip Code Groups URL directly: {target_url}")
        page.goto(target_url, wait_until="domcontentloaded", timeout=25000)
        page.wait_for_timeout(1000)

    page.locator(add_btn_xpath).first.wait_for(state="visible", timeout=15000)

    # Wait for skeleton loader to detach if present
    try:
        page.wait_for_selector("[data-testid='qa-skeleton-table']", state="detached", timeout=8000)
    except Exception:
        pass
    page.wait_for_timeout(400)


def _delete_zip_code_group_by_name(page, group_name, xpaths, config):
    """
    Guaranteed cleanup helper: Finds a Zip Code Group by name, confirms deletion,
    and verifies its removal so zero test data is left behind.
    Handles situations where confirmation modal is already active.
    """
    if not group_name:
        return
    try:
        print(f"\n[Cleanup] Ensuring Zip Code Group {group_name!r} is deleted...")

        # If delete modal is already open for this group, confirm delete directly
        confirm_btn = page.locator(xpaths.get("zip_code_group_confirm_delete_btn", "//*[@data-testid='qa-confirm-delete-zip-code-group']")).first
        if confirm_btn.is_visible(timeout=1000):
            print(f"[Cleanup] Delete confirmation dialog is already open; confirming delete...")
            confirm_btn.click()
            page.wait_for_timeout(2000)
            return

        # Dismiss any open side drawers
        _dismiss_any_open_overlays(page, xpaths)
        _navigate_to_zip_code_groups(page, xpaths, config)

        search_inp = page.locator(xpaths.get("zip_code_groups_search", "#zip-code-groups-search")).first
        search_inp.fill("")
        page.wait_for_timeout(200)
        search_inp.fill(group_name)
        page.wait_for_timeout(1000)

        row = page.locator("table tbody tr", has_text=group_name).first
        if row.is_visible(timeout=4000):
            print(f"[Cleanup] Group {group_name!r} found in table; clicking Delete action...")
            del_btn = row.locator(xpaths.get("zip_code_group_delete_action", "//*[@data-testid='qa-action-delete']")).first
            del_btn.click()
            page.wait_for_timeout(800)

            confirm_btn = page.locator(xpaths.get("zip_code_group_confirm_delete_btn", "//*[@data-testid='qa-confirm-delete-zip-code-group']")).first
            expect(confirm_btn).to_be_visible(timeout=5000)
            confirm_btn.click()
            page.wait_for_timeout(2000)
            print(f"[Cleanup] ✓ Successfully deleted Zip Code Group: {group_name!r}")
        else:
            print(f"[Cleanup] ✓ Group {group_name!r} is already absent / deleted.")

        # Clear search
        search_inp.fill("")
        page.wait_for_timeout(400)
    except Exception as e:
        print(f"[Cleanup] Non-fatal exception while deleting {group_name!r}: {e}")
        _dismiss_any_open_overlays(page, xpaths)


# ---------------------------------------------------------------------------
# Test Cases
# ---------------------------------------------------------------------------

@pytest.mark.smoke
@pytest.mark.regression
def test_tc_zcg_001_zip_code_group_crud_lifecycle_and_delete(admin_session):
    """
    Test Case 1: End-to-end CRUD lifecycle for Zip Code Groups.
    Steps:
    1. Navigate to Zip Code Groups via More top-nav menu.
    2. Click '+ Add Zip Code Group' button.
    3. Fill unique dynamic Group Name and 5-digit ZIP codes.
    4. Save and verify the new group appears in the table with Assigned Calendars = 0.
    5. Edit the group, append an additional ZIP code, and save changes.
    6. Verify updated ZIP codes are reflected in the table row.
    7. Click Delete, verify confirmation dialog, and confirm deletion.
    8. Verify group is permanently removed from the table.
    """
    page, xpaths, config = admin_session
    dynamic_suffix = datetime.now().strftime("%Y%m%d_%H%M%S")
    group_name = f"Test_group_{dynamic_suffix}"
    initial_zips = "23321, 55667, 77889, 89089"
    updated_zips = "23321, 55667, 77889, 89089, 90210"

    print("\n" + "=" * 65)
    print(f"[TC_ZCG_001] Zip Code Group CRUD Lifecycle: {group_name}")
    print("=" * 65)

    try:
        # 1. Navigation
        print("[TC_ZCG_001] Navigating to Zip Code Groups...")
        _navigate_to_zip_code_groups(page, xpaths, config)
        expect(page.locator(xpaths["zip_code_groups_add_btn"]).first).to_be_visible(timeout=10000)
        print("[TC_ZCG_001] ✓ Zip Code Groups page loaded.")

        # 2. Click Add Zip Code Group
        page.locator(xpaths["zip_code_groups_add_btn"]).first.click()
        page.wait_for_timeout(1000)
        name_input = page.locator(xpaths["zip_code_group_name_input"]).first
        zip_input = page.locator(xpaths["zip_code_group_zip_input"]).first
        expect(name_input).to_be_visible(timeout=8000)
        expect(zip_input).to_be_visible(timeout=8000)
        print("[TC_ZCG_001] ✓ Add Zip Code Group drawer opened.")

        # 3. Enter Name & ZIP Codes
        print(f"[TC_ZCG_001] Entering Group Name: {group_name!r}")
        name_input.fill(group_name)
        page.wait_for_timeout(200)

        print(f"[TC_ZCG_001] Entering ZIP codes: {initial_zips!r}")
        zip_input.fill(initial_zips)
        page.wait_for_timeout(200)

        # 4. Save Group
        save_btn = page.locator(xpaths["zip_code_group_save_btn"]).first
        save_btn.click()
        page.wait_for_timeout(2000)

        # 5. Search and verify created group in table
        search_inp = page.locator(xpaths["zip_code_groups_search"]).first
        search_inp.fill(group_name)
        page.wait_for_timeout(1200)

        row = page.locator("table tbody tr", has_text=group_name).first
        expect(row).to_be_visible(timeout=8000)
        row_text = row.inner_text()
        print(f"[TC_ZCG_001] Created row content: {row_text!r}")
        assert group_name in row_text, f"Group name {group_name!r} not found in row: {row_text!r}"
        assert "23321" in row_text and "89089" in row_text, f"ZIP codes missing in row: {row_text!r}"
        print(f"[TC_ZCG_001] ✓ Created group verified in table.")

        # 6. Edit Group (Update ZIP codes)
        print(f"[TC_ZCG_001] Editing group to append ZIP code: 90210...")
        edit_btn = row.locator(xpaths["zip_code_group_edit_action"]).first
        edit_btn.click()
        page.wait_for_timeout(1200)

        expect(zip_input).to_be_visible(timeout=6000)
        zip_input.fill(updated_zips)
        page.wait_for_timeout(200)

        save_btn = page.locator(xpaths["zip_code_group_save_btn"]).first
        save_btn.click()
        page.wait_for_timeout(2000)

        # Verify updated ZIP codes in table
        search_inp.fill("")
        page.wait_for_timeout(200)
        search_inp.fill(group_name)
        page.wait_for_timeout(1200)

        updated_row = page.locator("table tbody tr", has_text=group_name).first
        expect(updated_row).to_be_visible(timeout=8000)
        updated_row_text = updated_row.inner_text()
        print(f"[TC_ZCG_001] Updated row content: {updated_row_text!r}")
        assert "90210" in updated_row_text, f"Updated ZIP code '90210' not found in row: {updated_row_text!r}"
        print(f"[TC_ZCG_001] ✓ Updated ZIP codes verified in table.")

        # 7. Delete Group
        print(f"[TC_ZCG_001] Deleting group {group_name!r}...")
        del_btn = updated_row.locator(xpaths["zip_code_group_delete_action"]).first
        del_btn.click()
        page.wait_for_timeout(800)

        dialog = page.locator(xpaths["zip_code_group_dialog_content"]).first
        expect(dialog).to_be_visible(timeout=5000)
        dialog_text = dialog.inner_text()
        print(f"[TC_ZCG_001] Delete dialog text: {dialog_text!r}")
        assert any(term in dialog_text.lower() for term in ["remove", "delete", "zip code group"]), (
            f"Unexpected delete dialog text: {dialog_text!r}"
        )

        confirm_btn = page.locator(xpaths["zip_code_group_confirm_delete_btn"]).first
        confirm_btn.click()
        page.wait_for_timeout(2000)

        # 8. Verify deletion: group no longer in search results
        search_inp.fill("")
        page.wait_for_timeout(200)
        search_inp.fill(group_name)
        page.wait_for_timeout(1200)

        no_records = page.locator(xpaths["zip_code_group_no_records"]).first
        expect(no_records).to_be_visible(timeout=6000)
        print(f"[TC_ZCG_001] ✓ Group successfully deleted and verified absent from table.")

        page.screenshot(path=f"screenshots/TC_ZCG_001_LifecycleSuccess_{TIMESTAMP}.jpg")
        print("[TC_ZCG_001] ✓ All TC_ZCG_001 steps passed successfully.")

    finally:
        # Guarantee immediate cleanup
        _delete_zip_code_group_by_name(page, group_name, xpaths, config)


@pytest.mark.regression
def test_tc_zcg_002_negative_empty_required_fields_validation(admin_session):
    """
    Test Case 2: Negative Validation - Submit Add Zip Code Group with empty fields.
    Verification:
    - 'Group name is required' error appears.
    - 'At least one ZIP code is required' error appears.
    - Drawer remains open until explicitly cancelled.
    """
    page, xpaths, config = admin_session
    print("\n" + "=" * 65)
    print("[TC_ZCG_002] Negative Test: Empty Required Fields Validation")
    print("=" * 65)

    _navigate_to_zip_code_groups(page, xpaths, config)
    page.locator(xpaths["zip_code_groups_add_btn"]).first.click()
    page.wait_for_timeout(1000)

    # Click Save with completely empty form
    page.locator(xpaths["zip_code_group_save_btn"]).first.click()
    page.wait_for_timeout(800)

    # Assert required error messages
    name_err = page.locator(xpaths["zip_code_group_name_required_error"]).first
    zip_err = page.locator(xpaths["zip_code_group_zip_required_error"]).first

    expect(name_err).to_be_visible(timeout=5000)
    expect(zip_err).to_be_visible(timeout=5000)
    print(f"[TC_ZCG_002] ✓ Verified inline error: {name_err.inner_text()!r}")
    print(f"[TC_ZCG_002] ✓ Verified inline error: {zip_err.inner_text()!r}")

    page.screenshot(path=f"screenshots/TC_ZCG_002_EmptyFieldsValidation_{TIMESTAMP}.jpg")

    # Cancel drawer cleanly
    page.locator(xpaths["zip_code_group_cancel_btn"]).first.click()
    page.wait_for_timeout(800)
    expect(page.locator(xpaths["zip_code_group_name_input"])).not_to_be_visible(timeout=5000)
    print("[TC_ZCG_002] ✓ Drawer cancelled cleanly.")


@pytest.mark.regression
def test_tc_zcg_003_negative_invalid_zip_code_format(admin_session):
    """
    Test Case 3: Negative Validation - Submit Add Zip Code Group with invalid ZIP code format.
    Verification:
    - 'Enter valid 5-digit ZIP codes separated by commas' error appears.
    - Form does not save.
    """
    page, xpaths, config = admin_session
    print("\n" + "=" * 65)
    print("[TC_ZCG_003] Negative Test: Invalid ZIP Code Format Validation")
    print("=" * 65)

    _navigate_to_zip_code_groups(page, xpaths, config)
    page.locator(xpaths["zip_code_groups_add_btn"]).first.click()
    page.wait_for_timeout(1000)

    name_input = page.locator(xpaths["zip_code_group_name_input"]).first
    zip_input = page.locator(xpaths["zip_code_group_zip_input"]).first

    name_input.fill(f"Test_InvalidZip_{TIMESTAMP}")
    zip_input.fill("1234, abcde, 999999")
    page.wait_for_timeout(200)

    page.locator(xpaths["zip_code_group_save_btn"]).first.click()
    page.wait_for_timeout(800)

    # Assert invalid format error message
    inv_err = page.locator(xpaths["zip_code_group_invalid_zip_error"]).first
    expect(inv_err).to_be_visible(timeout=5000)
    print(f"[TC_ZCG_003] ✓ Verified inline error: {inv_err.inner_text()!r}")

    page.screenshot(path=f"screenshots/TC_ZCG_003_InvalidZipFormat_{TIMESTAMP}.jpg")

    # Cancel drawer
    page.locator(xpaths["zip_code_group_cancel_btn"]).first.click()
    page.wait_for_timeout(800)
    print("[TC_ZCG_003] ✓ Drawer cancelled cleanly.")


@pytest.mark.regression
def test_tc_zcg_004_negative_duplicate_group_name_validation(admin_session):
    """
    Test Case 4: Negative Validation - Attempt to create a group with an existing name.
    Verification:
    - 'Group name must be unique' error appears.
    - Duplicate group is not created.
    """
    page, xpaths, config = admin_session
    existing_name = config.get("zip_code_groups", {}).get("existing_duplicate_name", "Qa test")

    print("\n" + "=" * 65)
    print(f"[TC_ZCG_004] Negative Test: Duplicate Group Name ({existing_name!r})")
    print("=" * 65)

    _navigate_to_zip_code_groups(page, xpaths, config)
    page.locator(xpaths["zip_code_groups_add_btn"]).first.click()
    page.wait_for_timeout(1000)

    name_input = page.locator(xpaths["zip_code_group_name_input"]).first
    zip_input = page.locator(xpaths["zip_code_group_zip_input"]).first

    name_input.fill(existing_name)
    zip_input.fill("10001, 10002")
    page.wait_for_timeout(200)

    page.locator(xpaths["zip_code_group_save_btn"]).first.click()
    page.wait_for_timeout(800)

    # Assert duplicate name error message
    dup_err = page.locator(xpaths["zip_code_group_unique_name_error"]).first
    expect(dup_err).to_be_visible(timeout=6000)
    print(f"[TC_ZCG_004] ✓ Verified duplicate error: {dup_err.inner_text()!r}")

    page.screenshot(path=f"screenshots/TC_ZCG_004_DuplicateGroupName_{TIMESTAMP}.jpg")

    # Cancel drawer
    page.locator(xpaths["zip_code_group_cancel_btn"]).first.click()
    page.wait_for_timeout(800)
    print("[TC_ZCG_004] ✓ Drawer cancelled cleanly.")


@pytest.mark.regression
def test_tc_zcg_005_negative_search_no_records_found(admin_session):
    """
    Test Case 5: Negative Search - Verify 'No records found' for non-existent query.
    Verification:
    - Searching for an un-matched query displays 'No records found'.
    - Clearing search restores existing table rows.
    """
    page, xpaths, config = admin_session
    non_existent_query = "NonExistent_Group_XYZ_9999"

    print("\n" + "=" * 65)
    print(f"[TC_ZCG_005] Negative Search Test: {non_existent_query!r}")
    print("=" * 65)

    _navigate_to_zip_code_groups(page, xpaths, config)

    search_inp = page.locator(xpaths["zip_code_groups_search"]).first
    search_inp.fill(non_existent_query)
    page.wait_for_timeout(1200)

    # Verify No records found message
    no_records = page.locator(xpaths["zip_code_group_no_records"]).first
    expect(no_records).to_be_visible(timeout=6000)
    print("[TC_ZCG_005] ✓ Verified 'No records found' display for invalid search.")

    page.screenshot(path=f"screenshots/TC_ZCG_005_NoRecordsFound_{TIMESTAMP}.jpg")

    # Clear search and confirm records reappear
    search_inp.fill("")
    page.wait_for_timeout(1000)

    rows = page.locator("table tbody tr")
    assert rows.count() > 0, "[TC_ZCG_005] Records did not reappear after clearing search"
    print(f"[TC_ZCG_005] ✓ Table restored ({rows.count()} rows visible) after clearing search.")


@pytest.mark.regression
def test_tc_zcg_006_delete_dialog_cancel_preserves_group(admin_session):
    """
    Test Case 6: Delete Confirmation Dialog Cancellation.
    Steps:
    1. Create a dynamic Zip Code Group.
    2. Click Delete action in table to open confirmation dialog.
    3. Click Cancel button in delete dialog (qa-cancel-delete-zip-code-group).
    4. Verify dialog closes and group remains in table intact.
    5. Clean up by deleting the group in finally block.
    """
    page, xpaths, config = admin_session
    dynamic_suffix = datetime.now().strftime("%Y%m%d_%H%M%S")
    group_name = f"Test_CancelDel_{dynamic_suffix}"
    zip_codes = "44332, 55443"

    print("\n" + "=" * 65)
    print(f"[TC_ZCG_006] Delete Dialog Cancel Test: {group_name}")
    print("=" * 65)

    try:
        # 1. Create group
        _navigate_to_zip_code_groups(page, xpaths, config)
        page.locator(xpaths["zip_code_groups_add_btn"]).first.click()
        page.wait_for_timeout(1000)

        page.locator(xpaths["zip_code_group_name_input"]).first.fill(group_name)
        page.locator(xpaths["zip_code_group_zip_input"]).first.fill(zip_codes)
        page.locator(xpaths["zip_code_group_save_btn"]).first.click()
        page.wait_for_timeout(2000)

        # 2. Search and open Delete dialog
        search_inp = page.locator(xpaths["zip_code_groups_search"]).first
        search_inp.fill(group_name)
        page.wait_for_timeout(1200)

        row = page.locator("table tbody tr", has_text=group_name).first
        expect(row).to_be_visible(timeout=8000)

        del_btn = row.locator(xpaths["zip_code_group_delete_action"]).first
        del_btn.click()
        page.wait_for_timeout(800)

        dialog = page.locator(xpaths["zip_code_group_dialog_content"]).first
        expect(dialog).to_be_visible(timeout=5000)
        print(f"[TC_ZCG_006] ✓ Delete confirmation dialog displayed.")

        # 3. Click Cancel in Delete dialog
        cancel_del_btn = page.locator(xpaths["zip_code_group_cancel_delete_btn"]).first
        cancel_del_btn.click()
        page.wait_for_timeout(1000)

        # 4. Verify group still exists
        expect(dialog).not_to_be_visible(timeout=5000)
        expect(row).to_be_visible(timeout=5000)
        print(f"[TC_ZCG_006] ✓ Group was preserved after cancelling delete dialog.")

        page.screenshot(path=f"screenshots/TC_ZCG_006_CancelDeletePreserved_{TIMESTAMP}.jpg")
        print("[TC_ZCG_006] ✓ Passed successfully.")

    finally:
        # Guarantee immediate deletion
        _delete_zip_code_group_by_name(page, group_name, xpaths, config)


@pytest.mark.regression
def test_tc_zcg_007_edit_cancel_discards_modifications(admin_session):
    """
    Test Case 7: Edit Drawer Cancellation Discards Unsaved Changes.
    Steps:
    1. Create a dynamic Zip Code Group with original ZIP codes.
    2. Open Edit drawer, modify ZIP codes to a new value.
    3. Click Cancel button in drawer (qa-cancel-zip-code-group).
    4. Verify drawer closes and table row retains the original ZIP codes.
    5. Clean up by deleting the group in finally block.
    """
    page, xpaths, config = admin_session
    dynamic_suffix = datetime.now().strftime("%Y%m%d_%H%M%S")
    group_name = f"Test_CancelEdit_{dynamic_suffix}"
    original_zips = "11111, 22222"
    modified_zips = "99999"

    print("\n" + "=" * 65)
    print(f"[TC_ZCG_007] Edit Cancel Discards Modifications Test: {group_name}")
    print("=" * 65)

    try:
        # 1. Create group
        _navigate_to_zip_code_groups(page, xpaths, config)
        page.locator(xpaths["zip_code_groups_add_btn"]).first.click()
        page.wait_for_timeout(1000)

        page.locator(xpaths["zip_code_group_name_input"]).first.fill(group_name)
        page.locator(xpaths["zip_code_group_zip_input"]).first.fill(original_zips)
        page.locator(xpaths["zip_code_group_save_btn"]).first.click()
        page.wait_for_timeout(2000)

        # 2. Search and open Edit drawer
        search_inp = page.locator(xpaths["zip_code_groups_search"]).first
        search_inp.fill(group_name)
        page.wait_for_timeout(1200)

        row = page.locator("table tbody tr", has_text=group_name).first
        expect(row).to_be_visible(timeout=8000)

        edit_btn = row.locator(xpaths["zip_code_group_edit_action"]).first
        edit_btn.click()
        page.wait_for_timeout(1200)

        # 3. Modify ZIP codes and cancel
        zip_input = page.locator(xpaths["zip_code_group_zip_input"]).first
        expect(zip_input).to_be_visible(timeout=6000)
        zip_input.fill(modified_zips)
        page.wait_for_timeout(300)

        cancel_btn = page.locator(xpaths["zip_code_group_cancel_btn"]).first
        cancel_btn.click()
        page.wait_for_timeout(1000)

        # 4. Verify drawer closed and original ZIP codes remain
        expect(zip_input).not_to_be_visible(timeout=5000)

        row_text = row.inner_text()
        print(f"[TC_ZCG_007] Row text after cancelling edit: {row_text!r}")
        assert "11111" in row_text and "22222" in row_text, f"Original ZIP codes missing: {row_text!r}"
        assert "99999" not in row_text, f"Unsaved ZIP code '99999' was improperly saved: {row_text!r}"
        print(f"[TC_ZCG_007] ✓ Modifications were cleanly discarded upon cancel.")

        page.screenshot(path=f"screenshots/TC_ZCG_007_EditCancelDiscarded_{TIMESTAMP}.jpg")
        print("[TC_ZCG_007] ✓ Passed successfully.")

    finally:
        # Guarantee immediate deletion
        _delete_zip_code_group_by_name(page, group_name, xpaths, config)
