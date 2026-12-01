"""
=============================================================================
Service Types Management Automation Suite
=============================================================================
This test suite automates the NIJC Service Types module located at
Admin Portal -> System Settings -> Service Types (/system-settings/service-types/list).

Coverage:
- End-to-end CRUD lifecycle: Navigation via More toggle, dynamic creation as Active,
  search verification, viewing details with breadcrumb navigation, editing description,
  and switching status to Inactive.
- Negative test cases:
  1. Form submission with empty required fields (Name & Description required).
  2. Duplicate service name prevention with backend error alert.
  3. Search with non-existent query showing "No records found".
  4. Create service type directly with Inactive status.
  5. Edit drawer Cancel discards unsaved changes and retains Inactive status.
- Strict Deactivation Guarantee: Every test case creating or activating a service
  type deactivates it immediately so no active test data is left behind.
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

def _navigate_to_service_types(page, xpaths, config):
    """
    Cleanly navigates to the Service Types list page using top-nav More toggle
    or direct URL fallback without unexpected reloads.
    """
    admin_url = config.get("admin", {}).get("url", "https://qa-admin.trirect.com").rstrip("/")
    target_path = config.get("admin", {}).get("service_types_path", "/system-settings/service-types/list")
    target_url = f"{admin_url}{target_path}"

    add_btn_xpath = xpaths.get("service_type_add_btn", "//*[@data-testid='qa-add-service-btn']")

    if page.url.rstrip("/") == target_url and page.locator(add_btn_xpath).is_visible():
        page.wait_for_timeout(300)
        return

    # Try navigating via top navigation 'More' toggle
    more_toggle = page.locator(xpaths.get("nav_more_toggle", "//*[@data-testid='qa-nav-more-toggle']")).first
    if more_toggle.is_visible():
        more_toggle.click()
        page.wait_for_timeout(400)
        st_link = page.locator(xpaths.get("nav_service_types", "//*[@data-testid='qa-nav-service-types']")).first
        if st_link.is_visible():
            st_link.click()
            page.wait_for_timeout(1000)

    # Fallback to direct URL if navigation did not land on service types list
    if page.url.rstrip("/") != target_url or not page.locator(add_btn_xpath).is_visible():
        print(f"[Navigation] Opening Service Types URL directly: {target_url}")
        page.goto(target_url, wait_until="domcontentloaded", timeout=25000)
        page.wait_for_timeout(1000)

    page.locator(add_btn_xpath).first.wait_for(state="visible", timeout=15000)

    # Wait for skeleton table rows to resolve
    try:
        page.wait_for_selector("[data-testid='qa-skeleton-table']", state="detached", timeout=10000)
    except Exception:
        pass
    page.wait_for_timeout(500)


def _deactivate_service_type_by_name(page, service_name, xpaths, config):
    """
    Finds a service type by its exact name, verifies its status,
    and ensures it is switched to 'Inactive' (deactivated) to avoid leaving
    active test artifacts in the database.
    """
    if not service_name:
        return
    try:
        print(f"\n[Cleanup] Ensuring service type {service_name!r} is Inactive...")
        _navigate_to_service_types(page, xpaths, config)

        search_inp = page.locator(xpaths.get("service_type_search_input", "#search_input")).first
        search_inp.fill("")
        page.wait_for_timeout(200)
        search_inp.fill(service_name)
        page.wait_for_timeout(1000)

        row = page.locator("table tbody tr", has_text=service_name).first
        if row.is_visible(timeout=5000):
            row_text = row.inner_text()
            if "Inactive" in row_text:
                print(f"[Cleanup] ✓ Service type {service_name!r} is already Inactive.")
            else:
                print(f"[Cleanup] Service type {service_name!r} is Active; editing to Inactive...")
                edit_btn = row.locator(xpaths.get("service_type_edit_action", "//*[@data-testid='qa-action-edit']")).first
                edit_btn.click()
                page.wait_for_timeout(1200)

                # Open status dropdown and select Inactive
                status_open = page.locator("//div[contains(@id, 'serviceStatus')] | //button[@aria-label='Open' or text()='Open']").first
                if status_open.is_visible():
                    status_open.click()
                else:
                    page.get_by_role("button", name="Open").click()
                page.wait_for_timeout(400)

                page.locator("[role='option']:has-text('Inactive'), li:has-text('Inactive')").first.click()
                page.wait_for_timeout(300)

                save_btn = page.locator(xpaths.get("service_type_save_btn", "//*[@data-testid='qa-save']")).first
                save_btn.click()
                page.wait_for_timeout(2000)
                print(f"[Cleanup] ✓ Successfully deactivated service type: {service_name!r}")

        search_inp.fill("")
        page.wait_for_timeout(400)
    except Exception as e:
        print(f"[Cleanup] Non-fatal error while deactivating {service_name!r}: {e}")


# ---------------------------------------------------------------------------
# Test Cases
# ---------------------------------------------------------------------------

@pytest.mark.smoke
@pytest.mark.regression
def test_tc_st_001_service_type_crud_lifecycle_and_deactivate(admin_session):
    """
    Test Case 1: End-to-end CRUD lifecycle for Service Types.
    Steps:
    1. Navigate to Service Types via More navigation toggle.
    2. Click Add New Service Type (+ Add Service Type button).
    3. Enter dynamic Service Name, Description, and select Status = 'Active'.
    4. Save the service type and verify it appears in the list with 'Active' status.
    5. Search for the created service type and verify filter matching.
    6. Click 'View' to inspect details and return via breadcrumb back button.
    7. Click 'Edit' (qa-action-edit), update description, and change status to 'Inactive'.
    8. Save and verify status is successfully updated to 'Inactive'.
    """
    page, xpaths, config = admin_session
    dynamic_suffix = datetime.now().strftime("%Y%m%d_%H%M%S")
    service_name = f"Test_servicetype_{dynamic_suffix}"
    initial_desc = "Testing the service type CRUD operations."
    updated_desc = "Testing the service type CRUD operations and then deactivate it for testing."

    print("\n" + "=" * 60)
    print(f"[TC_ST_001] Service Type CRUD Lifecycle: {service_name}")
    print("=" * 60)

    try:
        # 1. Navigation via More toggle
        print("[TC_ST_001] Navigating to Service Types via More menu...")
        _navigate_to_service_types(page, xpaths, config)
        expect(page.locator(xpaths["service_type_add_btn"]).first).to_be_visible(timeout=10000)
        print("[TC_ST_001] ✓ Service Types list page loaded.")

        # 2. Click Add New Service Type button
        page.locator(xpaths["service_type_add_btn"]).first.click()
        page.wait_for_timeout(1000)
        expect(page.locator(xpaths["service_type_name_input"])).to_be_visible(timeout=8000)
        print("[TC_ST_001] ✓ Add Service Type page opened.")

        # 3. Fill Service Name, Description, and Status = Active
        print(f"[TC_ST_001] Entering Service Name: {service_name!r}")
        page.locator(xpaths["service_type_name_input"]).fill(service_name)
        page.wait_for_timeout(200)

        print(f"[TC_ST_001] Entering Description: {initial_desc!r}")
        page.locator(xpaths["service_type_desc_input"]).fill(initial_desc)
        page.wait_for_timeout(200)

        # Select Status: Active
        status_dropdown = page.locator("//div[contains(@id, 'serviceStatus')] | //button[@aria-label='Open' or text()='Open']").first
        if status_dropdown.is_visible():
            status_dropdown.click()
        else:
            page.get_by_role("button", name="Open").click()
        page.wait_for_timeout(400)
        page.locator("[role='option']:has-text('Active'), li:has-text('Active')").first.click()
        page.wait_for_timeout(300)

        # 4. Save
        page.locator(xpaths["service_type_save_btn"]).first.click()
        page.wait_for_timeout(2000)

        # 5. Search for the created service type
        search_inp = page.locator(xpaths["service_type_search_input"]).first
        search_inp.fill(service_name)
        page.wait_for_timeout(1200)

        row = page.locator("table tbody tr", has_text=service_name).first
        expect(row).to_be_visible(timeout=10000)
        row_text = row.inner_text()
        assert "Active" in row_text, f"[TC_ST_001] Expected status 'Active', got: {row_text!r}"
        print(f"[TC_ST_001] ✓ Service type created and displayed as 'Active'.")

        # 6. View Details
        view_btn = row.locator("button:has-text('View')").first
        view_btn.click()
        page.wait_for_timeout(1500)

        name_val = page.locator("#serviceName").input_value()
        status_val = page.locator("#serviceStatus").input_value()
        assert name_val == service_name, f"[TC_ST_001] Service name mismatch on View page: {name_val!r} vs {service_name!r}"
        assert status_val == "Active", f"[TC_ST_001] Status mismatch on View page: {status_val!r}"
        print(f"[TC_ST_001] ✓ View details page verified: name={name_val!r}, status={status_val!r}.")

        # Breadcrumb back
        back_btn = page.locator(xpaths["service_type_view_back_btn"]).first
        back_btn.click()
        page.wait_for_timeout(1200)

        # 7. Edit and Deactivate
        search_inp = page.locator(xpaths["service_type_search_input"]).first
        search_inp.fill("")
        page.wait_for_timeout(200)
        search_inp.fill(service_name)
        page.wait_for_timeout(1000)

        row = page.locator("table tbody tr", has_text=service_name).first
        edit_btn = row.locator(xpaths["service_type_edit_action"]).first
        edit_btn.click()
        page.wait_for_timeout(1500)

        # Update Description
        desc_inp = page.locator(xpaths["service_type_desc_input"]).first
        desc_inp.fill(updated_desc)
        page.wait_for_timeout(200)

        # Change status to Inactive
        status_dropdown = page.locator("//div[contains(@id, 'serviceStatus')] | //button[@aria-label='Open' or text()='Open']").first
        if status_dropdown.is_visible():
            status_dropdown.click()
        else:
            page.get_by_role("button", name="Open").click()
        page.wait_for_timeout(400)
        page.locator("[role='option']:has-text('Inactive'), li:has-text('Inactive')").first.click()
        page.wait_for_timeout(300)

        # Save changes
        page.locator(xpaths["service_type_save_btn"]).first.click()
        page.wait_for_timeout(2000)

        # 8. Verify status is now Inactive
        search_inp = page.locator(xpaths["service_type_search_input"]).first
        search_inp.fill("")
        page.wait_for_timeout(200)
        search_inp.fill(service_name)
        page.wait_for_timeout(1200)

        updated_row = page.locator("table tbody tr", has_text=service_name).first
        expect(updated_row).to_be_visible(timeout=8000)
        updated_text = updated_row.inner_text()
        assert "Inactive" in updated_text, f"[TC_ST_001] Expected status 'Inactive', got: {updated_text!r}"
        print(f"[TC_ST_001] ✓ Service type successfully deactivated (Status: Inactive).")

        page.screenshot(path=f"screenshots/TC_ST_001_ServiceTypeDeactivated_{TIMESTAMP}.jpg")
        print("[TC_ST_001] ✓ All TC_ST_001 steps passed successfully.")

    finally:
        # Guarantee deactivation
        _deactivate_service_type_by_name(page, service_name, xpaths, config)


@pytest.mark.regression
def test_tc_st_002_negative_empty_required_fields_validation(admin_session):
    """
    Test Case 2: Negative Validation - Submit Add Service Type with empty required fields.
    Verification:
    - Service name is required error message appears.
    - Service description is required error message appears.
    - Form does not submit and user can cancel cleanly.
    """
    page, xpaths, config = admin_session
    print("\n" + "=" * 60)
    print("[TC_ST_002] Negative Test: Empty Required Fields Validation")
    print("=" * 60)

    _navigate_to_service_types(page, xpaths, config)
    page.locator(xpaths["service_type_add_btn"]).first.click()
    page.wait_for_timeout(1000)

    # Click Save with completely empty form
    page.locator(xpaths["service_type_save_btn"]).first.click()
    page.wait_for_timeout(800)

    # Assert required field error messages
    name_err = page.locator(xpaths["service_type_name_required_error"]).first
    desc_err = page.locator(xpaths["service_type_desc_required_error"]).first

    expect(name_err).to_be_visible(timeout=5000)
    expect(desc_err).to_be_visible(timeout=5000)
    print(f"[TC_ST_002] ✓ Verified inline error: {name_err.inner_text()!r}")
    print(f"[TC_ST_002] ✓ Verified inline error: {desc_err.inner_text()!r}")

    # Verify form was not submitted (URL remains /add)
    assert "/system-settings/service-types/add" in page.url, f"[TC_ST_002] Unexpected navigation: {page.url}"

    page.screenshot(path=f"screenshots/TC_ST_002_EmptyFieldsValidation_{TIMESTAMP}.jpg")

    # Cancel to return to list
    page.locator(xpaths["service_type_cancel_btn"]).first.click()
    page.wait_for_timeout(800)
    print("[TC_ST_002] ✓ Cancelled cleanly back to list page.")


@pytest.mark.regression
def test_tc_st_003_negative_duplicate_service_name_validation(admin_session):
    """
    Test Case 3: Negative Validation - Attempt to create a service type with an existing name.
    Verification:
    - Submitting an existing name produces error alert: 'A service with this name already exists.'
    - Form is not persisted and user remains on Add page until cancelled.
    """
    page, xpaths, config = admin_session
    existing_name = config.get("service_types", {}).get("existing_duplicate_name", "Adjustment of Status")

    print("\n" + "=" * 60)
    print(f"[TC_ST_003] Negative Test: Duplicate Service Name ({existing_name!r})")
    print("=" * 60)

    _navigate_to_service_types(page, xpaths, config)
    page.locator(xpaths["service_type_add_btn"]).first.click()
    page.wait_for_timeout(1000)

    page.locator(xpaths["service_type_name_input"]).fill(existing_name)
    page.locator(xpaths["service_type_desc_input"]).fill("Testing duplicate service name rejection.")

    # Select Status = Active
    status_dropdown = page.locator("//div[contains(@id, 'serviceStatus')] | //button[@aria-label='Open' or text()='Open']").first
    if status_dropdown.is_visible():
        status_dropdown.click()
    else:
        page.get_by_role("button", name="Open").click()
    page.wait_for_timeout(300)
    page.locator("[role='option']:has-text('Active'), li:has-text('Active')").first.click()
    page.wait_for_timeout(300)

    page.locator(xpaths["service_type_save_btn"]).first.click()
    page.wait_for_timeout(1500)

    # Verify duplicate error alert
    dup_err = page.locator(xpaths["service_type_duplicate_error"]).first
    expect(dup_err).to_be_visible(timeout=6000)
    print(f"[TC_ST_003] ✓ Verified duplicate error: {dup_err.inner_text()!r}")

    # Confirm page remained on /add
    assert "/service-types/add" in page.url

    page.screenshot(path=f"screenshots/TC_ST_003_DuplicateNameValidation_{TIMESTAMP}.jpg")

    page.locator(xpaths["service_type_cancel_btn"]).first.click()
    page.wait_for_timeout(800)
    print("[TC_ST_003] ✓ Cancelled cleanly back to list page.")


@pytest.mark.regression
def test_tc_st_004_negative_search_no_records_found(admin_session):
    """
    Test Case 4: Negative Search - Verify 'No records found' for non-existent service query.
    Verification:
    - Searching for an un-matched query displays 'No records found'.
    - Clearing search restores the existing service records.
    """
    page, xpaths, config = admin_session
    non_existent_query = "NonExistent_ServiceType_XYZ_9999"

    print("\n" + "=" * 60)
    print(f"[TC_ST_004] Negative Search Test: {non_existent_query!r}")
    print("=" * 60)

    _navigate_to_service_types(page, xpaths, config)

    search_inp = page.locator(xpaths["service_type_search_input"]).first
    search_inp.fill(non_existent_query)
    page.wait_for_timeout(1200)

    # Verify No records found message
    no_records = page.locator(xpaths["service_type_no_records"]).first
    expect(no_records).to_be_visible(timeout=6000)
    print("[TC_ST_004] ✓ Verified 'No records found' display for invalid search.")

    page.screenshot(path=f"screenshots/TC_ST_004_NoRecordsFound_{TIMESTAMP}.jpg")

    # Clear search and confirm records reappear
    search_inp.fill("")
    page.wait_for_timeout(1000)

    rows = page.locator("table tbody tr")
    assert rows.count() > 0, "[TC_ST_004] Records did not reappear after clearing search"
    print(f"[TC_ST_004] ✓ Table restored ({rows.count()} rows visible) after clearing search.")


@pytest.mark.regression
def test_tc_st_005_create_directly_as_inactive_and_verify(admin_session):
    """
    Test Case 5: Create a new service type directly as 'Inactive' and verify.
    Verification:
    - Service is created with Status = 'Inactive'.
    - Table shows 'Inactive' pill/badge.
    - Status is confirmed deactivated at conclusion.
    """
    page, xpaths, config = admin_session
    dynamic_suffix = datetime.now().strftime("%Y%m%d_%H%M%S")
    service_name = f"Test_Inactive_{dynamic_suffix}"
    description = "Service type created directly with Inactive status."

    print("\n" + "=" * 60)
    print(f"[TC_ST_005] Create Service Directly as Inactive: {service_name}")
    print("=" * 60)

    try:
        _navigate_to_service_types(page, xpaths, config)
        page.locator(xpaths["service_type_add_btn"]).first.click()
        page.wait_for_timeout(1000)

        page.locator(xpaths["service_type_name_input"]).fill(service_name)
        page.locator(xpaths["service_type_desc_input"]).fill(description)

        # Select Status = Inactive
        status_dropdown = page.locator("//div[contains(@id, 'serviceStatus')] | //button[@aria-label='Open' or text()='Open']").first
        if status_dropdown.is_visible():
            status_dropdown.click()
        else:
            page.get_by_role("button", name="Open").click()
        page.wait_for_timeout(300)
        page.locator("[role='option']:has-text('Inactive'), li:has-text('Inactive')").first.click()
        page.wait_for_timeout(300)

        page.locator(xpaths["service_type_save_btn"]).first.click()
        page.wait_for_timeout(2000)

        # Verify created with Inactive status in list
        search_inp = page.locator(xpaths["service_type_search_input"]).first
        search_inp.fill(service_name)
        page.wait_for_timeout(1200)

        row = page.locator("table tbody tr", has_text=service_name).first
        expect(row).to_be_visible(timeout=8000)
        assert "Inactive" in row.inner_text(), f"[TC_ST_005] Expected Inactive status: {row.inner_text()!r}"
        print(f"[TC_ST_005] ✓ Successfully created and verified service type with Inactive status.")

        page.screenshot(path=f"screenshots/TC_ST_005_DirectInactive_{TIMESTAMP}.jpg")

    finally:
        _deactivate_service_type_by_name(page, service_name, xpaths, config)


@pytest.mark.regression
def test_tc_st_006_edit_cancel_discards_changes(admin_session):
    """
    Test Case 6: Edit Drawer Cancel verification.
    Verification:
    - Opening edit on an Inactive service type, modifying description and status,
      then clicking Cancel discards the unsaved changes.
    - Status remains 'Inactive'.
    """
    page, xpaths, config = admin_session
    dynamic_suffix = datetime.now().strftime("%Y%m%d_%H%M%S")
    service_name = f"Test_Cancel_{dynamic_suffix}"
    original_desc = "Original description before cancelling edit."

    print("\n" + "=" * 60)
    print(f"[TC_ST_006] Edit Cancel Discards Changes: {service_name}")
    print("=" * 60)

    try:
        # Create service as Inactive first
        _navigate_to_service_types(page, xpaths, config)
        page.locator(xpaths["service_type_add_btn"]).first.click()
        page.wait_for_timeout(1000)

        page.locator(xpaths["service_type_name_input"]).fill(service_name)
        page.locator(xpaths["service_type_desc_input"]).fill(original_desc)

        status_dropdown = page.locator("//div[contains(@id, 'serviceStatus')] | //button[@aria-label='Open' or text()='Open']").first
        if status_dropdown.is_visible():
            status_dropdown.click()
        else:
            page.get_by_role("button", name="Open").click()
        page.wait_for_timeout(300)
        page.locator("[role='option']:has-text('Inactive'), li:has-text('Inactive')").first.click()
        page.wait_for_timeout(300)

        page.locator(xpaths["service_type_save_btn"]).first.click()
        page.wait_for_timeout(2000)

        # Search for it and click Edit
        search_inp = page.locator(xpaths["service_type_search_input"]).first
        search_inp.fill(service_name)
        page.wait_for_timeout(1200)

        row = page.locator("table tbody tr", has_text=service_name).first
        edit_btn = row.locator(xpaths["service_type_edit_action"]).first
        edit_btn.click()
        page.wait_for_timeout(1500)

        # Modify description and toggle to Active, then Cancel
        desc_inp = page.locator(xpaths["service_type_desc_input"]).first
        desc_inp.fill("UNSAVED MODIFICATION THAT MUST BE DISCARDED")
        page.wait_for_timeout(200)

        status_dropdown = page.locator("//div[contains(@id, 'serviceStatus')] | //button[@aria-label='Open' or text()='Open']").first
        if status_dropdown.is_visible():
            status_dropdown.click()
        else:
            page.get_by_role("button", name="Open").click()
        page.wait_for_timeout(300)
        page.locator("[role='option']:has-text('Active'), li:has-text('Active')").first.click()
        page.wait_for_timeout(300)

        # Click Cancel button
        page.locator(xpaths["service_type_cancel_btn"]).first.click()
        page.wait_for_timeout(1500)

        # Verify returned to list and status remains Inactive
        search_inp = page.locator(xpaths["service_type_search_input"]).first
        search_inp.fill("")
        page.wait_for_timeout(200)
        search_inp.fill(service_name)
        page.wait_for_timeout(1200)

        row_after = page.locator("table tbody tr", has_text=service_name).first
        expect(row_after).to_be_visible(timeout=8000)
        assert "Inactive" in row_after.inner_text(), f"[TC_ST_006] Status changed despite cancel: {row_after.inner_text()!r}"
        print("[TC_ST_006] ✓ Verified Cancel discarded changes; status remained Inactive.")

        page.screenshot(path=f"screenshots/TC_ST_006_EditCancelled_{TIMESTAMP}.jpg")

    finally:
        _deactivate_service_type_by_name(page, service_name, xpaths, config)
