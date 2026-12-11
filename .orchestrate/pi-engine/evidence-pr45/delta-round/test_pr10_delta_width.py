"""The ROOT-PR45-DELTA width lanes: lanes 4 / 5 / 9 measured against the composer column.

The fix round b957a668e wrapped both RunningSubAgents mounts in Chat.svelte with
the composer's own max-w-[58rem]/widescreen wrapper. This module re-asserts the
geometry LIVE for the three lanes the operator's sighting named — the console
card (lane 4), the grouped running-card rows (lane 5), and the steer strip with
its 2-queued counter (lane 9) — at the kit's default 1920x1080 viewport, and
saves its screenshots to /tmp/swarm-pr10/delta/ so the delta verdict carries the
geometry next to the full lane screenshots.
"""

from __future__ import annotations

import re
import uuid
from pathlib import Path

import pytest
from playwright.sync_api import Page, expect

from integration.chat.agent_subagents import (  # noqa: F401 the shared lane fixtures
    agent_model,
    delegation_script,
    sub_admin,
    subagents_instance,
    sidecar,
    subagents_on,
)
from utils.chat_ui import expect_reply, send, typing_cursor, replies
from e2e.chat.agent_composer import _agent_page, _steer_note

pytestmark = [pytest.mark.journey, pytest.mark.requires_browser, pytest.mark.requires_source]

SHOTS = Path("/tmp/swarm-pr10/delta")

# The composer's own column wrapper (MessageInput ~line 1823) and the
# RunningSubAgents mount root the fix wrapped (`div.mx-2.mb-1.overflow-x-hidden`
# inside it). Both devices must sit inside the wrapper's inner column.
COLUMN_PROBE = """
() => {
    const box = (el) => {
        if (!el) return null;
        const r = el.getBoundingClientRect();
        return { left: r.left, right: r.right, width: r.width };
    };
    const wrappers = [...document.querySelectorAll('div')].filter(
        (d) => typeof d.className === 'string'
            && d.className.includes('max-w-[58rem]')
            && d.className.includes('inset-x-0')
    );
    return { viewport: window.innerWidth, composer: box(wrappers.at(-1)) };
}
"""


def _box(page: Page, el) -> dict:
    box = el.bounding_box()
    assert box is not None, "the measured element rendered no box"
    return box


def _assert_on_column(page: Page, boxes: dict, el) -> None:
    """The device's box must sit inside the composer wrapper's inner column."""
    composer = boxes["composer"]
    assert composer is not None, "composer column wrapper not found"
    assert boxes["viewport"] == 1920, f"viewport moved off 1920: {boxes['viewport']}"
    box = _box(page, el)
    inset_left = composer["left"] + 16  # wrapper px-2 + mount mx-2
    inset_right = composer["right"] - 16
    assert box["x"] >= inset_left - 2, f"device overflows LEFT off the column: {box} vs composer {composer}"
    assert (box["x"] + box["width"]) <= inset_right + 2, (
        f"device overflows RIGHT off the column: x+width={box['x'] + box['width']} vs column-right {inset_right}"
    )


def _mount_root(page: Page):
    return page.locator("div.mx-2.mb-1.overflow-x-hidden").first


# --------------------------------------------------------------------------- lane 4: the delegation console card


def test_delta_lane4_the_console_card_rides_the_column(
    page_for, sub_admin, subagents_on, agent_model
):
    page = _agent_page(page_for, sub_admin, subagents_on)
    task = f"SLOW delta lane4 card {uuid.uuid4().hex[:8]} answer me"
    send(page, delegation_script(task, "delta-width-stage"))
    mount = _mount_root(page)
    label = mount.get_by_text("foreground · blocks the turn").first
    expect(label).to_be_visible(timeout=30_000)
    # scope to the mount so the sent script text in the user bubble cannot
    # stand in for the delegation row
    row = mount.get_by_text(re.compile(re.escape(task.split("::")[0].strip()))).first
    expect(row).to_be_visible(timeout=20_000)

    # The measured device is the foreground group block inside the mount the
    # fix wrapped — group label + delegation row (they settle fast; the live
    # streaming console card is only a seconds-long window, so the width is
    # asserted on the whole mount block and the row it renders). This is the
    # exact element that spanned the full viewport before b957a668e.
    group = mount.locator("div.uppercase").filter(
        has_text="foreground · blocks the turn"
    ).first
    boxes = page.evaluate(COLUMN_PROBE)
    _assert_on_column(page, boxes, group)
    _assert_on_column(page, boxes, row)
    _assert_on_column(page, boxes, mount)
    page.screenshot(path=str(SHOTS / "delta-lane4-width.png"), full_page=True)

    expect_reply(page, "chained:", timeout=180_000)


# --------------------------------------------------------------------------- lane 5: the running-card rows


def test_delta_lane5_the_running_card_rows_ride_the_column(
    page_for, sub_admin, subagents_on, agent_model
):
    page = _agent_page(page_for, sub_admin, subagents_on)
    task = f"delta lane5 row child {uuid.uuid4().hex[:8]} answer me"
    send(page, delegation_script(task, "delta-width-stage", background=True))
    expect_reply(page, "dispatched", timeout=180_000)

    rows = page.get_by_text("background · report when done").first
    expect(rows).to_be_visible(timeout=30_000)
    row_button = page.get_by_role("button", name=re.compile(re.escape(task.split("::")[0].strip()))).first
    expect(row_button).to_be_visible(timeout=30_000)

    boxes = page.evaluate(COLUMN_PROBE)
    _assert_on_column(page, boxes, rows)
    _assert_on_column(page, boxes, row_button)
    _assert_on_column(page, boxes, _mount_root(page))
    page.screenshot(path=str(SHOTS / "delta-lane5-width.png"), full_page=True)


# --------------------------------------------------------------------------- lane 9: the steer strip + counter


def test_delta_lane9_the_steer_strip_and_counter_ride_the_column(
    page_for, sub_admin, subagents_on, agent_model
):
    page = _agent_page(page_for, sub_admin, subagents_on)
    send(page, "SLOW")
    expect(typing_cursor(replies(page).last)).to_be_visible(timeout=30_000)

    send(page, f"ECHO: delta steer one {uuid.uuid4().hex[:8]}")
    expect(_steer_note(page)).to_be_visible(timeout=15_000)
    send(page, f"ECHO: delta steer two {uuid.uuid4().hex[:8]}")
    counter = page.get_by_text("2 queued").first
    expect(counter).to_be_visible(timeout=15_000)

    strip = page.locator("div.rounded-2xl").filter(
        has_text="queued · delivered at next turn"
    ).first
    boxes = page.evaluate(COLUMN_PROBE)
    _assert_on_column(page, boxes, strip)
    _assert_on_column(page, boxes, counter)
    _assert_on_column(page, boxes, _mount_root(page))
    page.screenshot(path=str(SHOTS / "delta-lane9-width.png"), full_page=True)

    expect(page.get_by_text(re.compile(r"echoed: delta steer one")).first).to_be_visible(
        timeout=180_000
    )
    expect(page.get_by_text(re.compile(r"echoed: delta steer two")).first).to_be_visible(
        timeout=180_000
    )
