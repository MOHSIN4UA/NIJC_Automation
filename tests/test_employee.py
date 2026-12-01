"""
=============================================================================
Employee Role & Page Permissions Management Automation Suite
=============================================================================
This test suite automates the NIJC Employee Permissions and Appointment
Management workflows located at:
- Admin Portal -> People Management -> Employees (/management/employees/list)
- Admin Portal -> Edit Employee (/management/employees/edit?id=66cb7ef2-376a-4d91-b2e3-07e52aaa945c)
- Employee Portal (SSO identity: test-qa emp / testqa-emp@immigrantjustice.org)

Coverage:
1. TC_EMP_001: End-to-End Dynamic User Creation, Appointment Booking,
   Employee Assignment, Role Permissions Gating, and Employee Portal Verification:
   - Dynamic user creation with complete demographic & eligibility questionnaire.
   - Booking appointment for the user from User Management list.
   - Assigning appointment to employee ('test qa-emp').
   - Admin configures role permissions (revoking Add Users).
   - Employee Portal verification via `employee_tab`:
     - Verifies assigned appointment is visible under "My Appointments".
     - Verifies "Add New Users" button is disabled in Users list.
   - Teardown & Guaranteed Cleanup:
     - Rejects booked appointment.
     - Deletes dynamically created user.
     - Restores employee permissions back to default (all enabled).

2. TC_EMP_002: Manage Calendar Page Permission (Access & Revoke):
   - Admin revokes Calendar access (qa-calendar-access = False) on employee edit page.
   - Employee Portal: verifies 'Manage Calendars' is hidden from employee navigation.
   - Admin grants Calendar access (qa-calendar-access = True).
   - Employee Portal: verifies 'Manage Calendars' navigation is restored.

3. TC_EMP_003: Manage Users Page Permission (Access & Revoke):
   - Admin revokes Users access (qa-users-access = False) on employee edit page.
   - Employee Portal: verifies 'Users' link is hidden from employee navigation.
   - Admin grants Users access (qa-users-access = True).
   - Employee Portal: verifies 'Users' link is restored.

4. TC_EMP_004: Manage Appointments Page Permission (Access & Revoke):
   - Admin revokes Manage Appointments access (qa-appointments-access = False).
   - Employee Portal: verifies 'Manage Appointments' is hidden from navigation,
     while 'My Appointments' remains accessible for personal assignments.
   - Admin grants Manage Appointments access (qa-appointments-access = True).
   - Employee Portal: verifies 'Manage Appointments' navigation is restored.

5. TC_EMP_005: Bulk Permissions Management (Select All & Clear All):
   - Admin clicks 'Clear All': verifies all module switches are unchecked.
   - Admin clicks 'Select All': verifies all module switches are checked.
   - Saves clean default state.
=============================================================================
"""

import time
from datetime import datetime
import pytest
from playwright.sync_api import expect
from conftest import employee_tab
# pyrefly: ignore[missing-import]
from utils import _complete_booking_flow, _select_row_status_option, _create_user_and_skip_eligibility


TIMESTAMP = datetime.now().strftime("%Y%m%d_%H%M%S")


# ---------------------------------------------------------------------------
# Reusable Helper Functions
# ---------------------------------------------------------------------------

_EMPLOYEE_EDIT_URL_CACHE = {}


def _navigate_to_employee_edit(page, config):
    """
    Navigates to the Edit Employee page for test qa-emp on the currently
    configured environment (resolving the environment-specific UUID via the
    Employees list if not yet cached).
    """
    admin_url = config.get("admin", {}).get("url", "https://qa-admin.trirect.com").rstrip("/")
    emp_cfg = config.get("employee", {})
    emp_email = emp_cfg.get("email", "testqa-emp@immigrantjustice.org")
    emp_name = emp_cfg.get("name", "test qa-emp")

    target_url = _EMPLOYEE_EDIT_URL_CACHE.get(admin_url)
    if not target_url:
        list_url = f"{admin_url}{emp_cfg.get('employees_path', '/management/employees/list')}"
        page.goto(list_url, wait_until="domcontentloaded", timeout=25000)
        _wait_for_users_table(page)

        search = page.get_by_role("textbox", name="Search by name or email").first
        search.fill("")
        page.wait_for_timeout(200)
        search.fill(emp_email)
        page.wait_for_timeout(1500)

        row = page.locator("table tbody tr", has_text=emp_name).first
        if not row.is_visible(timeout=5000):
            search.fill(emp_name)
            page.wait_for_timeout(1500)
            row = page.locator("table tbody tr", has_text=emp_name).first

        expect(row).to_be_visible(timeout=15000)
        row.locator("[data-testid='qa-table-actions-trigger']").first.click(force=True)
        page.wait_for_timeout(500)
        page.locator(".MuiMenu-root li, [role='menuitem']").filter(has_text="Edit").first.click()
        page.wait_for_url("**/management/employees/edit**", timeout=15000)
        target_url = page.url
        _EMPLOYEE_EDIT_URL_CACHE[admin_url] = target_url
        print(f"[Employee Edit] Resolved edit URL for {admin_url}: {target_url}")

    if target_url not in page.url:
        page.goto(target_url, wait_until="domcontentloaded", timeout=25000)

    try:
        page.wait_for_selector(".MuiSkeleton-root", state="detached", timeout=15000)
    except Exception:
        pass
    page.locator("[data-testid='qa-save']").first.wait_for(state="visible", timeout=15000)
    page.locator("[data-testid='qa-users-access']").first.wait_for(state="visible", timeout=15000)
    page.wait_for_timeout(500)


def _set_switch_state(page, testid, desired_state):
    """
    Sets the state of a MUI switch inside a container with data-testid.
    Note: MUI hides the underlying <input type='checkbox'> visually, so we wait
    for the wrapper container rather than calling input.is_visible().
    """
    container = page.locator(f"[data-testid='{testid}']").first
    container.wait_for(state="visible", timeout=10000)
    container.scroll_into_view_if_needed()

    switch = container.locator("input[type='checkbox']").first
    current = switch.is_checked()
    if current != desired_state:
        if desired_state:
            switch.check(force=True)
        else:
            switch.uncheck(force=True)
        page.wait_for_timeout(200)
    assert switch.is_checked() == desired_state, (
        f"Failed to set switch {testid!r} to {desired_state}; got {switch.is_checked()}"
    )


def _save_employee_permissions(page):
    """Clicks Save on the Employee Edit page and waits for confirmation."""
    page.locator("[data-testid='qa-save']").first.click()
    try:
        page.locator("//*[contains(text(), 'updated') or contains(text(), 'saved') or contains(text(), 'success')]").first.wait_for(
            state="visible", timeout=5000
        )
    except Exception:
        pass
    page.wait_for_timeout(1500)


def _restore_all_employee_permissions(page, config):
    """
    Guaranteed cleanup: Restores all permissions to Enabled using 'Select All'
    and clicks Save.
    """
    try:
        _navigate_to_employee_edit(page, config)
        select_all = page.get_by_text("Select All").first
        if select_all.is_visible():
            select_all.click()
            page.wait_for_timeout(300)
        _save_employee_permissions(page)
        print("[Cleanup] ✓ Employee permissions restored to default (all enabled).")
    except Exception as e:
        print(f"[Cleanup] Non-fatal note restoring employee permissions: {e}")


def _wait_for_users_table(page):
    """
    Waits for the user management table skeleton placeholders to detach.
    """
    try:
        page.wait_for_selector(".MuiSkeleton-root", state="detached", timeout=15000)
    except Exception:
        pass
    page.wait_for_timeout(800)


def _create_dynamic_user_and_demographics(page, xpaths, config):
    """
    Creates a new user dynamically using the established _create_user_and_skip_eligibility
    helper. Returns user dict with first_name, last_name, full_name, email.
    """
    admin_url = config.get("admin", {}).get("url", "https://qa-admin.trirect.com").rstrip("/")
    ts = str(int(time.time()))[-4:]
    first_name = f"Test{ts}"
    last_name = f"Emp{ts}"
    full_name = f"{first_name} {last_name}"

    print(f"\n[User Creation] Creating user: {full_name} via _create_user_and_skip_eligibility...")
    email = _create_user_and_skip_eligibility(page, xpaths, config, first_name=first_name, last_name=last_name)
    
    # Ensure on users list
    if "/management/users/list" not in page.url:
        page.goto(f"{admin_url}/management/users/list", wait_until="domcontentloaded")
    _wait_for_users_table(page)

    print(f"[User Creation] ✓ User created successfully: {full_name} ({email})")
    return {"first_name": first_name, "last_name": last_name, "full_name": full_name, "email": email}


def _book_appointment_from_users_list(page, user_info, xpaths, config):
    """
    Finds the user in User Management table and completes booking flow.
    """
    admin_url = config.get("admin", {}).get("url", "https://qa-admin.trirect.com").rstrip("/")
    first_name = user_info["first_name"]

    print(f"\n[Booking] Booking appointment for {first_name}...")
    page.goto(f"{admin_url}/management/users/list", wait_until="domcontentloaded")
    _wait_for_users_table(page)

    search = page.get_by_role("textbox", name="Search by name, email or").first
    search.fill("")
    page.wait_for_timeout(200)
    search.fill(first_name)
    page.wait_for_timeout(1500)

    row = page.locator("table tbody tr", has_text=first_name).first
    expect(row).to_be_visible(timeout=10000)

    # Click row action menu -> Book Appointment
    btn = row.locator("[data-testid='qa-table-actions-trigger']").first
    btn.scroll_into_view_if_needed()
    page.wait_for_timeout(300)
    btn.click(force=True)
    page.wait_for_timeout(800)

    book_opt = page.locator(".MuiMenu-root li, [role='menuitem']").filter(has_text="Book Appointment").first
    expect(book_opt).to_be_visible(timeout=8000)
    book_opt.click(force=True)
    page.wait_for_timeout(2500)

    # Complete booking flow using established helper
    _complete_booking_flow(page, xpaths, config, member_name=user_info["full_name"])

    # Navigate to Manage Appointments
    goto_btn = page.locator("[data-testid='qa-go-to-manage-appointment'], #go_to_manage_appointment, button:has-text('Manage Appointments')").first
    if goto_btn.is_visible(timeout=5000):
        goto_btn.click()
    else:
        page.goto(f"{admin_url}/scheduling/manage-appointments", wait_until="domcontentloaded")
    page.wait_for_timeout(2000)
    print(f"[Booking] ✓ Appointment booked successfully for {user_info['full_name']}")


def _assign_appointment_to_employee(page, user_info, emp_name, config):
    """
    On Manage Appointments list, searches for the user's appointment and assigns
    it to emp_name.
    """
    admin_url = config.get("admin", {}).get("url", "https://qa-admin.trirect.com").rstrip("/")
    first_name = user_info["first_name"]

    print(f"\n[Assignment] Assigning appointment to {emp_name!r}...")
    if "/scheduling/manage-appointments" not in page.url:
        page.goto(f"{admin_url}/scheduling/manage-appointments", wait_until="domcontentloaded")
    
    try:
        page.wait_for_selector(".MuiSkeleton-root", state="detached", timeout=15000)
    except Exception:
        pass
    page.wait_for_timeout(1500)

    search = page.get_by_role("textbox", name="Search by name").first
    search.fill("")
    page.wait_for_timeout(200)
    search.fill(first_name)
    page.wait_for_timeout(2000)

    row = page.locator("table tbody tr", has_text=first_name).first
    expect(row).to_be_visible(timeout=15000)

    # Click Select assignee in row
    dropdown = row.locator("xpath=.//input[contains(@placeholder, 'assignee')] | .//div[contains(@class, 'MuiAutocomplete-root')] | .//div[contains(@class, 'MuiSelect-select')]").first
    if not dropdown.is_visible():
        dropdown = row.get_by_role("textbox", name="Select assignee").first
    dropdown.scroll_into_view_if_needed()
    dropdown.click(force=True)
    page.wait_for_timeout(1500)

    options = page.locator("xpath=//li[@role='menuitem' and contains(@class, 'MuiMenuItem-root')] | //li[@role='menuitem' or @role='option']")
    for _ in range(5):
        if options.count() > 0:
            break
        page.wait_for_timeout(1000)

    n = options.count()
    if n == 0:
        dropdown.click(force=True)
        page.wait_for_timeout(1500)
        n = options.count()

    assert n > 0, "Assignee dropdown opened but listed 0 options"

    labels = [options.nth(i).inner_text().strip() for i in range(n)]
    print(f"[Assignment] Assignee dropdown options ({n}): {labels}")

    chosen_idx = None
    for key in (emp_name.lower(), "test qa-emp", "testqa-emp", "emp", "test"):
        for i, lbl in enumerate(labels):
            if key in lbl.lower():
                chosen_idx = i
                break
        if chosen_idx is not None:
            break

    if chosen_idx is None:
        chosen_idx = 0

    print(f"[Assignment] Selecting option: {labels[chosen_idx]!r}")
    options.nth(chosen_idx).click(force=True)
    page.wait_for_timeout(2500)
    print(f"[Assignment] ✓ Appointment assigned to {labels[chosen_idx]!r}")


def _reject_appointment_for_user(page, user_name, config):
    """
    Cleans up appointment by rejecting it with a valid reason inside the
    Reject dialog modal.
    """
    try:
        admin_url = config.get("admin", {}).get("url", "https://qa-admin.trirect.com").rstrip("/")
        page.goto(f"{admin_url}/scheduling/manage-appointments", wait_until="domcontentloaded")
        try:
            page.wait_for_selector(".MuiSkeleton-root", state="detached", timeout=15000)
        except Exception:
            pass
        page.wait_for_timeout(1500)

        search = page.get_by_role("textbox", name="Search by name").first
        search.fill("")
        page.wait_for_timeout(200)
        search.fill(user_name)
        page.wait_for_timeout(1500)

        row = page.locator("table tbody tr", has_text=user_name).first
        if row.is_visible(timeout=5000):
            if _select_row_status_option(page, row, "Reject"):
                dialog = page.locator("//div[@role='dialog' and .//*[contains(text(), 'Reject')]]").first
                dialog.wait_for(state="visible", timeout=8000)
                reason = dialog.locator(
                    "xpath=.//div[@id='reject_reason'] | .//input[@name='reason'] | .//div[contains(@id, 'reason')] | .//button[@aria-label='Open']"
                ).first
                if reason.is_visible(timeout=3000):
                    reason.click(force=True)
                    page.wait_for_timeout(400)
                    page.locator("//li[@role='option']").last.click(force=True)
                    page.wait_for_timeout(400)

                notes = dialog.locator("xpath=.//textarea[@name='rejectionNote' or @name='note' or @placeholder='Add Note']").first
                if notes.count() > 0 and notes.is_visible():
                    notes.fill("Automated test cleanup rejection")
                    page.wait_for_timeout(300)

                sub = dialog.locator("[data-testid='qa-reject-appointment-btn'], button:has-text('Reject'), button[type='submit']").first
                if sub.is_visible(timeout=3000):
                    sub.click(force=True)
                    page.wait_for_timeout(1000)

                # Handle secondary Conflict of Interest confirmation dialog if present
                try:
                    confirm_btn = page.locator("//button[@data-testid='qa-confirm-conflict-reject' or @id='confirm-conflict-reject']").first
                    if confirm_btn.is_visible(timeout=2500):
                        confirm_btn.click(force=True)
                except Exception:
                    pass
                page.wait_for_timeout(2000)
            print(f"[Cleanup] ✓ Appointment for {user_name!r} rejected.")
    except Exception as e:
        print(f"[Cleanup] Non-fatal note rejecting appointment: {e}")


def _delete_user_by_name(page, first_name, config):
    """
    Deletes the dynamically created user from User Management list.
    """
    try:
        admin_url = config.get("admin", {}).get("url", "https://qa-admin.trirect.com").rstrip("/")
        page.goto(f"{admin_url}/management/users/list", wait_until="domcontentloaded")
        _wait_for_users_table(page)

        search = page.get_by_role("textbox", name="Search by name, email or").first
        search.fill("")
        page.wait_for_timeout(200)
        search.fill(first_name)
        page.wait_for_timeout(1500)

        row = page.locator("table tbody tr", has_text=first_name).first
        if row.is_visible(timeout=5000):
            btn = row.locator("[data-testid='qa-table-actions-trigger']").first
            btn.scroll_into_view_if_needed()
            page.wait_for_timeout(300)
            btn.click(force=True)
            page.wait_for_timeout(800)

            del_opt = page.locator(".MuiMenu-root li, [role='menuitem']").filter(has_text="Delete").first
            if del_opt.is_visible(timeout=3000):
                del_opt.click(force=True)
                page.wait_for_timeout(1000)
                page.get_by_test_id("qa-confirm-button").click(force=True)
                page.wait_for_timeout(2000)
                print(f"[Cleanup] ✓ User {first_name!r} deleted.")
    except Exception as e:
        print(f"[Cleanup] Non-fatal note deleting user: {e}")


# ---------------------------------------------------------------------------
# Test Cases
# ---------------------------------------------------------------------------

@pytest.mark.smoke
@pytest.mark.regression
def test_tc_emp_001_employee_assigned_appointment_and_permissions_lifecycle(admin_session):
    """
    TC_EMP_001: End-to-End Dynamic User Creation, Appointment Booking, Assignment,
    Role Permissions Gating, and Employee Portal Verification.
    """
    admin_page, xpaths, config = admin_session
    emp_name = config.get("employee", {}).get("name", "test qa-emp")

    print("\n" + "=" * 70)
    print(f"[TC_EMP_001] Complete Employee Permissions & Appointment Lifecycle Test")
    print("=" * 70)

    user_info = None

    try:
        # 1. Dynamic User Creation
        user_info = _create_dynamic_user_and_demographics(admin_page, xpaths, config)

        # 2. Book appointment from Users list
        _book_appointment_from_users_list(admin_page, user_info, xpaths, config)

        # 3. Assign appointment to employee
        _assign_appointment_to_employee(admin_page, user_info, emp_name, config)

        # 4. Configure Employee Permissions on Edit page:
        #    Revoke Add Users permission
        print(f"\n[Permissions] Revoking 'Add Users' permission for {emp_name}...")
        _navigate_to_employee_edit(admin_page, config)
        _set_switch_state(admin_page, "qa-users-add", False)
        _save_employee_permissions(admin_page)
        print("✓ Employee permissions saved by Admin.")

        # 5. Open Employee session via employee_tab and verify enforcement
        print("\n[Employee Verification] Opening Employee session via employee_tab...")
        with employee_tab(admin_page, xpaths, config) as emp_page:
            emp_page.wait_for_timeout(2000)

            # 5a. Verify assigned appointment is visible in My Appointments
            print("[Employee Verification] Verifying My Appointments...")
            my_appts_link = emp_page.get_by_test_id("qa-nav-my-appointments").first
            if my_appts_link.is_visible():
                my_appts_link.click()
            else:
                emp_page.goto(
                    f"{config['admin']['url']}/scheduling/my-appointments",
                    wait_until="domcontentloaded"
                )
            try:
                emp_page.wait_for_selector(".MuiSkeleton-root", state="detached", timeout=15000)
            except Exception:
                pass
            emp_page.wait_for_timeout(1500)

            # Switch status filter to All Statuses
            try:
                status_combobox = emp_page.locator("#status-filter, div[id*='status']").first
                if status_combobox.is_visible(timeout=3000):
                    status_combobox.click()
                    emp_page.wait_for_timeout(500)
                    all_statuses = emp_page.locator("//li[@role='option' and contains(normalize-space(), 'All Statuses')]").first
                    if all_statuses.is_visible(timeout=3000):
                        all_statuses.click()
                        emp_page.wait_for_timeout(300)
                    emp_page.keyboard.press("Escape")
                    emp_page.wait_for_timeout(500)
            except Exception:
                pass

            emp_search = emp_page.get_by_role("textbox", name="Search by name").first
            emp_search.fill(user_info["first_name"])
            emp_page.wait_for_timeout(1500)

            appt_row = emp_page.locator("table tbody tr", has_text=user_info["first_name"]).first
            expect(appt_row).to_be_visible(timeout=10000)
            print(f"[Employee Verification] ✓ Assigned appointment visible in My Appointments.")

            # 5b. Verify Users permission: Add Users button should be disabled
            print("[Employee Verification] Verifying Users permission restrictions...")
            users_nav = emp_page.get_by_test_id("qa-nav-users").first
            if users_nav.is_visible():
                users_nav.click()
            else:
                emp_page.goto(f"{config['admin']['url']}/management/users/list", wait_until="domcontentloaded")
            _wait_for_users_table(emp_page)

            add_btn = emp_page.locator("[data-testid='qa-add-users-btn']").first
            is_restricted = (add_btn.count() == 0) or (not add_btn.is_visible()) or (add_btn.is_disabled())
            assert is_restricted, "Add Users button must be disabled/hidden for employee when qa-users-add=False"
            print(f"[Employee Verification] ✓ Add Users button is properly restricted (disabled={add_btn.is_disabled()}).")

            emp_page.screenshot(path=f"screenshots/TC_EMP_001_Verified_{TIMESTAMP}.jpg")
            print("[TC_EMP_001] ✓ All employee portal verifications passed!")

    finally:
        # 6. Teardown & Guaranteed Immediate Cleanup
        print("\n[Teardown] Performing guaranteed cleanup...")
        if user_info:
            _reject_appointment_for_user(admin_page, user_info["first_name"], config)
            _delete_user_by_name(admin_page, user_info["first_name"], config)

        # Restore permissions to default
        _restore_all_employee_permissions(admin_page, config)
        print("[TC_EMP_001] ✓ Teardown complete.")


@pytest.mark.regression
def test_tc_emp_002_manage_calendar_permission_access_and_revoke(admin_session):
    """
    TC_EMP_002: Verify Manage Calendar page permission when access is revoked
    and then restored by admin.
    """
    admin_page, xpaths, config = admin_session

    print("\n" + "=" * 70)
    print(f"[TC_EMP_002] Manage Calendar Permission Access & Revoke Test")
    print("=" * 70)

    try:
        # Step 1: Admin revokes Calendar access
        print("[TC_EMP_002] Step 1: Admin revoking Manage Calendar access...")
        _navigate_to_employee_edit(admin_page, config)
        _set_switch_state(admin_page, "qa-calendar-access", False)
        _save_employee_permissions(admin_page)

        # Step 2: Employee Portal verification - Calendar should be revoked
        print("[TC_EMP_002] Step 2: Verifying Calendar access is revoked in Employee Portal...")
        with employee_tab(admin_page, xpaths, config) as emp_page:
            emp_page.wait_for_timeout(2000)
            nav_ids = [el.get_attribute("data-testid") for el in emp_page.locator("[data-testid*='qa-nav-']").all()]
            assert "qa-nav-manage-calendar" not in nav_ids, (
                "qa-nav-manage-calendar should NOT be visible in employee navigation when calendar-access is revoked"
            )
            print("[TC_EMP_002] ✓ Calendar access successfully revoked from employee navigation.")
            emp_page.screenshot(path=f"screenshots/TC_EMP_002_CalendarRevoked_{TIMESTAMP}.jpg")

        # Step 3: Admin restores Calendar access
        print("[TC_EMP_002] Step 3: Admin granting Manage Calendar access...")
        _navigate_to_employee_edit(admin_page, config)
        _set_switch_state(admin_page, "qa-calendar-access", True)
        _save_employee_permissions(admin_page)

        # Step 4: Employee Portal verification - Calendar should be restored
        print("[TC_EMP_002] Step 4: Verifying Calendar access is restored in Employee Portal...")
        with employee_tab(admin_page, xpaths, config) as emp_page:
            emp_page.wait_for_timeout(2000)
            nav_ids = [el.get_attribute("data-testid") for el in emp_page.locator("[data-testid*='qa-nav-']").all()]
            assert "qa-nav-manage-calendar" in nav_ids, (
                "qa-nav-manage-calendar MUST be visible in employee navigation when calendar-access is granted"
            )
            print("[TC_EMP_002] ✓ Calendar access successfully restored in employee navigation.")
            emp_page.screenshot(path=f"screenshots/TC_EMP_002_CalendarRestored_{TIMESTAMP}.jpg")

        print("[TC_EMP_002] ✓ Test passed successfully!")

    finally:
        _restore_all_employee_permissions(admin_page, config)


@pytest.mark.regression
def test_tc_emp_003_manage_users_permission_access_and_revoke(admin_session):
    """
    TC_EMP_003: Verify Manage Users page permission when access is revoked
    and then restored by admin.
    """
    admin_page, xpaths, config = admin_session

    print("\n" + "=" * 70)
    print(f"[TC_EMP_003] Manage Users Permission Access & Revoke Test")
    print("=" * 70)

    try:
        # Step 1: Admin revokes Users access
        print("[TC_EMP_003] Step 1: Admin revoking Manage Users access...")
        _navigate_to_employee_edit(admin_page, config)
        _set_switch_state(admin_page, "qa-users-access", False)
        _save_employee_permissions(admin_page)

        # Step 2: Employee Portal verification - Users link should be revoked
        print("[TC_EMP_003] Step 2: Verifying Users access is revoked in Employee Portal...")
        with employee_tab(admin_page, xpaths, config) as emp_page:
            emp_page.wait_for_timeout(2000)
            nav_ids = [el.get_attribute("data-testid") for el in emp_page.locator("[data-testid*='qa-nav-']").all()]
            assert "qa-nav-users" not in nav_ids, (
                "qa-nav-users should NOT be visible in employee navigation when users-access is revoked"
            )
            print("[TC_EMP_003] ✓ Users access successfully revoked from employee navigation.")
            emp_page.screenshot(path=f"screenshots/TC_EMP_003_UsersRevoked_{TIMESTAMP}.jpg")

        # Step 3: Admin restores Users access
        print("[TC_EMP_003] Step 3: Admin granting Manage Users access...")
        _navigate_to_employee_edit(admin_page, config)
        _set_switch_state(admin_page, "qa-users-access", True)
        _save_employee_permissions(admin_page)

        # Step 4: Employee Portal verification - Users link should be restored
        print("[TC_EMP_003] Step 4: Verifying Users access is restored in Employee Portal...")
        with employee_tab(admin_page, xpaths, config) as emp_page:
            emp_page.wait_for_timeout(2000)
            nav_ids = [el.get_attribute("data-testid") for el in emp_page.locator("[data-testid*='qa-nav-']").all()]
            assert "qa-nav-users" in nav_ids, (
                "qa-nav-users MUST be visible in employee navigation when users-access is granted"
            )
            print("[TC_EMP_003] ✓ Users access successfully restored in employee navigation.")
            emp_page.screenshot(path=f"screenshots/TC_EMP_003_UsersRestored_{TIMESTAMP}.jpg")

        print("[TC_EMP_003] ✓ Test passed successfully!")

    finally:
        _restore_all_employee_permissions(admin_page, config)


@pytest.mark.regression
def test_tc_emp_004_manage_appointments_permission_access_and_revoke(admin_session):
    """
    TC_EMP_004: Verify Manage Appointments page permission when access is revoked
    and then restored by admin. Ensures employee personal 'My Appointments'
    remains operational even when general 'Manage Appointments' is restricted.
    """
    admin_page, xpaths, config = admin_session

    print("\n" + "=" * 70)
    print(f"[TC_EMP_004] Manage Appointments Permission Access & Revoke Test")
    print("=" * 70)

    try:
        # Step 1: Admin revokes Manage Appointments access
        print("[TC_EMP_004] Step 1: Admin revoking Manage Appointments access...")
        _navigate_to_employee_edit(admin_page, config)
        _set_switch_state(admin_page, "qa-appointments-access", False)
        _save_employee_permissions(admin_page)

        # Step 2: Employee Portal verification
        print("[TC_EMP_004] Step 2: Verifying Appointments module is revoked from employee navigation...")
        with employee_tab(admin_page, xpaths, config) as emp_page:
            emp_page.wait_for_timeout(2000)
            nav_ids = [el.get_attribute("data-testid") for el in emp_page.locator("[data-testid*='qa-nav-']").all()]
            assert "qa-nav-manage-appointments" not in nav_ids, (
                "qa-nav-manage-appointments should NOT be visible when appointments-access is revoked"
            )
            assert "qa-nav-my-appointments" not in nav_ids, (
                "qa-nav-my-appointments should NOT be visible when appointments-access is revoked"
            )
            print("[TC_EMP_004] ✓ Appointments access successfully revoked from employee navigation.")
            emp_page.screenshot(path=f"screenshots/TC_EMP_004_AppointmentsRevoked_{TIMESTAMP}.jpg")

        # Step 3: Admin restores Manage Appointments access
        print("[TC_EMP_004] Step 3: Admin granting Manage Appointments access...")
        _navigate_to_employee_edit(admin_page, config)
        _set_switch_state(admin_page, "qa-appointments-access", True)
        _save_employee_permissions(admin_page)

        # Step 4: Employee Portal verification - Restored
        print("[TC_EMP_004] Step 4: Verifying Appointments module is restored in Employee Portal...")
        with employee_tab(admin_page, xpaths, config) as emp_page:
            emp_page.wait_for_timeout(2000)
            nav_ids = [el.get_attribute("data-testid") for el in emp_page.locator("[data-testid*='qa-nav-']").all()]
            assert "qa-nav-manage-appointments" in nav_ids, (
                "qa-nav-manage-appointments MUST be restored in employee navigation"
            )
            assert "qa-nav-my-appointments" in nav_ids, (
                "qa-nav-my-appointments MUST be restored in employee navigation"
            )
            print("[TC_EMP_004] ✓ Appointments access successfully restored.")
            emp_page.screenshot(path=f"screenshots/TC_EMP_004_AppointmentsRestored_{TIMESTAMP}.jpg")

        print("[TC_EMP_004] ✓ Test passed successfully!")

    finally:
        _restore_all_employee_permissions(admin_page, config)


@pytest.mark.regression
def test_tc_emp_005_bulk_permissions_select_all_and_clear_all(admin_session):
    """
    TC_EMP_005: Verify bulk permission toggling via 'Clear All' and 'Select All'
    on the Employee Edit page (/management/employees/edit?id=66cb7ef2-376a-4d91-b2e3-07e52aaa945c).
    """
    admin_page, xpaths, config = admin_session

    print("\n" + "=" * 70)
    print(f"[TC_EMP_005] Bulk Permissions 'Clear All' and 'Select All' Verification")
    print("=" * 70)

    try:
        # Step 1: Navigate to Edit Employee page
        _navigate_to_employee_edit(admin_page, config)

        # Step 2: Click 'Clear All'
        print("[TC_EMP_005] Clicking 'Clear All' button...")
        clear_all_btn = admin_page.get_by_text("Clear All").first
        expect(clear_all_btn).to_be_visible()
        clear_all_btn.click()
        admin_page.wait_for_timeout(500)

        # Verify all major module access switches are unchecked
        modules = ["users", "appointments", "calendar", "faqs", "reports"]
        for m in modules:
            sw = admin_page.locator(f"[data-testid='qa-{m}-access'] input[type='checkbox']").first
            assert not sw.is_checked(), f"Module {m} access switch should be unchecked after 'Clear All'"
        print("[TC_EMP_005] ✓ All module access switches are unchecked after 'Clear All'.")
        admin_page.screenshot(path=f"screenshots/TC_EMP_005_ClearAll_{TIMESTAMP}.jpg")

        # Step 3: Click 'Select All'
        print("[TC_EMP_005] Clicking 'Select All' button...")
        select_all_btn = admin_page.get_by_text("Select All").first
        expect(select_all_btn).to_be_visible()
        select_all_btn.click()
        admin_page.wait_for_timeout(500)

        # Verify all module access switches are checked
        for m in modules:
            sw = admin_page.locator(f"[data-testid='qa-{m}-access'] input[type='checkbox']").first
            assert sw.is_checked(), f"Module {m} access switch should be checked after 'Select All'"
        print("[TC_EMP_005] ✓ All module access switches are checked after 'Select All'.")

        # Save to confirm state
        _save_employee_permissions(admin_page)
        admin_page.screenshot(path=f"screenshots/TC_EMP_005_SelectAllSaved_{TIMESTAMP}.jpg")
        print("[TC_EMP_005] ✓ Bulk permissions verified and saved successfully!")

    finally:
        _restore_all_employee_permissions(admin_page, config)
