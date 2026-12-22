"""Every state-changing inbox operation: import the chat list, pick streaks."""

import re
import secrets
from collections import Counter
from urllib.parse import urlsplit

from django.db import transaction
from django.db.models import F, Q
from django.utils import timezone

from inbox import streak
from inbox.adapters import Chat
from inbox.models import Conversation, TikTokAccount

# Profile pictures are only taken from TikTok's own image hosts, over https, so
# a bad import cannot make the Streaks page load a picture from anywhere else.
AVATAR_HOSTS = ("tiktokcdn.com", "tiktokcdn-us.com", "tiktokcdn-eu.com")
MAX_AVATAR = 1000


def clean_avatar(value):
    """The picture link if it is a short https link on a TikTok image host, else ""."""
    if (
        not isinstance(value, str)
        or not value
        or "\0" in value
        or len(value) > MAX_AVATAR
    ):
        return ""
    try:
        parts = urlsplit(value)
        host, port = parts.hostname or "", parts.port
    except ValueError:
        return ""
    ok = (
        parts.scheme == "https"
        and port in (None, 443)
        and not parts.username
        and any(host == h or host.endswith("." + h) for h in AVATAR_HOSTS)
    )
    return value if ok else ""


UID = re.compile(r"[0-9]{5,25}")


def clean_uid(value):
    """TikTok's number for a contact if it is 5 to 25 digits, else ""."""
    return value if isinstance(value, str) and UID.fullmatch(value) else ""


def picture_file(url):
    """Which picture a link is, ignoring the size, format and expiry TikTok adds,
    so the same picture matches across reads. "" for no link."""
    if not url:
        return ""
    return urlsplit(url).path.split("~")[0].rsplit(".", 1)[0]


# A "chat" keyed by an activity line ("You shared a video") with no @name or
# profile link is a notification row, not a chat.
ACTIVITY = re.compile(
    r"^(you\s+)?(sent|shared|replied|reacted|liked|forwarded)\b", re.I
)


def not_a_chat(handle):
    """True for a key that is an activity line or has no letter or digit (a lone
    emoji, with or without the "#2" that keeps same-named chats apart)."""
    if handle.startswith(("@", "~")):  # "~" marks a chat named only by symbols
        return False
    text = re.sub(r"#\d+$", "", handle).strip()
    return bool(ACTIVITY.match(handle.strip())) or not any(c.isalnum() for c in text)


def hide_non_chats(account):
    """Hide notification rows stored by an earlier read (hidden, not deleted), so
    they leave the list without waiting for the next read. Returns how many."""
    stale = [
        c.pk
        for c in account.conversations.filter(removed=False)
        if not_a_chat(c.handle)
    ]
    if stale:
        Conversation.objects.filter(pk__in=stale).update(removed=True)
    return len(stale)


SESSION_KEY = "tiktok_account"
MAX_ACCOUNTS = 5
MAX_LABEL = 60
# The quick read's plan: the chats at the top of the list, and every streak chat.
# QUICK_STREAKS matches the laptop helper's cap on handles.
QUICK_TOP = 50
QUICK_STREAKS = 200


def selected_account(request):
    """The TikTok account the owner picked in this browser session, else their
    first one; None when they have none yet. Only the owner's own accounts count,
    so a stale or forged session value falls back to the first."""
    accounts = owner_accounts(request)
    if not accounts:
        return None
    pk = request.session.get(SESSION_KEY)
    return next((a for a in accounts if a.pk == pk), accounts[0])


def owner_accounts(request):
    """The signed-in user's accounts, read once per request."""
    if not hasattr(request, "_tiktok_accounts"):
        request._tiktok_accounts = list(
            TikTokAccount.objects.filter(owner=request.user)
        )
    return request._tiktok_accounts


def current_account(request):
    """The account every page works on; the first one is created on first use."""
    account = selected_account(request)
    if account is None:
        account = TikTokAccount.objects.create(owner=request.user)
        request._tiktok_accounts = [account]
    return account


def account_named_in(request, data):
    """The account a page says its data belongs to (`data["account"]`, set when
    the page was drawn), so a switch in another tab cannot send a chat list or a
    send log to the wrong account. Falls back to the active account; an id that is
    not the owner's is ignored."""
    pk = data.get("account") if isinstance(data, dict) else None
    if isinstance(pk, int) and not isinstance(pk, bool):
        account = TikTokAccount.objects.filter(owner=request.user, pk=pk).first()
        if account is not None:
            return account
    return current_account(request)


def viewed_account(request):
    """The account a page is drawn for. Normally the active one; a GET `?as=<id>`
    shows another of the owner's accounts without switching (the browser fetches
    the other accounts' pages ahead of time so a switch is instant). Read-only:
    the session is not touched, and an id that is not the owner's is ignored."""
    raw = request.GET.get("as", "")
    if raw.isascii() and raw.isdigit() and len(raw) <= 18:
        pk = int(raw)
        account = next((a for a in owner_accounts(request) if a.pk == pk), None)
        if account is not None:
            return account
    return current_account(request)


def select_account(request, pk):
    """Make one of the owner's accounts the active one. None if it is not theirs."""
    account = TikTokAccount.objects.filter(owner=request.user, pk=pk).first()
    if account is not None:
        request.session[SESSION_KEY] = account.pk
    return account


def add_account(user, label):
    """Add another TikTok account with its own browser folder on the laptop.
    A blank name becomes "Account N". Raises ValueError (text safe to show) for a
    name that is too long, one already in use, or too many accounts."""
    label = " ".join(str(label or "").replace("\0", "").split())
    if len(label) > MAX_LABEL:
        raise ValueError(f"Give the account a name of 1 to {MAX_LABEL} characters.")
    existing = TikTokAccount.objects.filter(owner=user)
    if existing.count() >= MAX_ACCOUNTS:
        raise ValueError(f"You can link at most {MAX_ACCOUNTS} accounts.")
    if not label:  # the next Connect renames it after the TikTok @name
        used = {a.label.casefold() for a in existing}
        n = 2
        while f"Account {n}".casefold() in used:
            n += 1
        label = f"Account {n}"
    if any(a.label.casefold() == label.casefold() for a in existing):
        raise ValueError("You already have an account with that name.")
    return TikTokAccount.objects.create(
        owner=user, label=label, profile=secrets.token_hex(4)
    )


def remove_account(request, pk):
    """Unlink one account and delete its chats and send history. The last one
    cannot be removed. Returns the account removed, or None."""
    accounts = list(TikTokAccount.objects.filter(owner=request.user))
    target = next((a for a in accounts if a.pk == pk), None)
    if target is None:
        return None
    if len(accounts) < 2:
        raise ValueError("You need at least one account.")
    target.delete()
    return target


def merge_chats(keep, drop):
    """Fold the chat `drop` into `keep`: `keep` takes over `drop`'s handle, name,
    picture, place and send history, and the larger streak. `drop` is deleted.
    Returns `keep`."""
    drop.sends.update(conversation=keep)
    if drop.streak_days > keep.streak_days:
        keep.streak_days = drop.streak_days
        keep.streak_manual = drop.streak_manual
    keep.awaiting_reply = keep.awaiting_reply or drop.awaiting_reply
    keep.send_paused = keep.send_paused or drop.send_paused
    keep.is_group = keep.is_group or drop.is_group
    keep.removed = keep.removed and drop.removed
    for field in (
        "handle",
        "name",
        "preview",
        "last_message_at",
        "unread",
        "avatar_url",
        "position",
        "seen_at",
    ):
        setattr(keep, field, getattr(drop, field))
    keep.tiktok_id = drop.tiktok_id or keep.tiktok_id
    keep.is_new = False
    keep.rename_of = None
    keep.not_found_at = None  # the merged chat was just listed
    drop.delete()  # frees the handle before keep takes it
    keep.save()
    return keep


def _match(known, by_uid, chat, uid):
    """The stored chat this read's chat is, or None if it is new.

    The number comes first: it survives a new @name, name or picture. Without one
    the handle decides. A handle whose stored chat has a different number now
    belongs to someone else; that old chat gives the handle up."""
    by_handle = known.get(chat.handle)
    old = by_uid.get(uid) if uid else None
    if old is None:
        if by_handle and uid and by_handle.tiktok_id not in ("", uid):
            known.pop(chat.handle)
            by_handle.handle = f"{by_handle.handle[:180]}~{by_handle.pk}"
            by_handle.save(update_fields=["handle"])
            return None
        return by_handle
    if by_handle and by_handle.pk != old.pk:
        known.pop(chat.handle)  # an earlier read stored this person twice
        known.pop(old.handle, None)
        return merge_chats(old, by_handle)
    known.pop(old.handle, None)
    return old


MAX_CHANGES = 20


def _change_notice(old, name, avatar, now):
    """The `renamed_*` fields to store when this read found a stored chat under a
    new name or with a new picture; {} when nothing changed (an earlier notice the
    owner has not dismissed stays as it is). The picture counts as new when its file
    differs (the size and expiry TikTok adds to the link do not count). A second
    name change keeps the ORIGINAL old name; a change back to it drops the name part."""
    renamed = bool(old.name and name and old.name != name)
    repicked = bool(
        avatar
        and old.avatar_url
        and picture_file(avatar) != picture_file(old.avatar_url)
    )
    if not (renamed or repicked):
        return {}
    original = old.renamed_from if old.renamed_at else ""
    before = (original or old.name) if renamed else original
    if before == name:  # back to the name it had before the notice
        before = ""
        if not repicked:
            return {"renamed_from": "", "renamed_at": None}
    return {"renamed_from": before[:200], "renamed_at": now}


def _drop_missing(account, listed):
    """Handle the chats a non-empty read did not list (`listed` is the set of pks
    it did). Each visible one counts a miss. A chat with no streak is hidden on
    its first miss; a chat with a streak (typed in or from a badge) on its second
    miss in a row. Hidden means removed, no streak, not new, no notice; the row
    stays, and `missed_reads > 0` marks it as gone from TikTok so a later read that
    lists it restores it. A chat a visible chat points to with `rename_of` is kept
    (the "Same person?" question needs it). A streak TikTok showed as a badge is
    set to 0 on the first miss; a streak the owner typed in stays until hidden."""
    missing = Conversation.objects.filter(account=account, removed=False).exclude(
        pk__in=listed
    )
    missing.update(missed_reads=F("missed_reads") + 1)
    needed = account.conversations.filter(
        removed=False, rename_of__isnull=False
    ).values("rename_of")
    gone = missing.filter(Q(streak_days=0) | Q(missed_reads__gte=2)).exclude(
        pk__in=needed
    )
    gone.update(
        removed=True,
        streak_days=0,
        streak_manual=False,
        is_new=False,
        not_found_at=None,
    )
    missing.filter(streak_days__gt=0, streak_manual=False).update(streak_days=0)


@transaction.atomic
def _store(account, chats, changes=None, partial=False, quick_check=None):
    now = timezone.now()
    check_from = quick_check["from"] if quick_check is not None else None
    moved = 0  # chats from the stop point down that had a streak before this read
    created_below = []
    rows = list(Conversation.objects.filter(account=account))
    known = {c.handle: c for c in rows}
    by_uid = {c.tiktok_id: c for c in rows if c.tiktok_id}
    created = []
    listed = set()
    first_read = not rows
    for place, chat in enumerate(chats):
        uid = clean_uid(chat.uid)
        days = streak.parse_badge(chat.streak_badge)
        old = _match(known, by_uid, chat, uid)
        if (
            changes is not None
            and len(changes) < MAX_CHANGES
            and old is not None
            and old.name
            and chat.name
            and old.name != chat.name
        ):
            changes.append({"from": old.name[:200], "to": chat.name[:200]})
        below = check_from is not None and place >= check_from
        if below and old is not None and old.streak_days > 0:
            moved += 1  # read before the fields below are overwritten
        manual = bool(old and old.streak_manual)
        if days:
            manual = False  # TikTok's own badge wins over the owner's number
        elif manual:
            days = old.streak_days
        defaults = {
            "handle": chat.handle,
            "name": chat.name,
            "preview": chat.preview,
            "last_message_at": chat.last_at,
            "unread": chat.unread,
            "streak_days": days,
            "streak_manual": manual,
            "seen_at": now,
            "position": place,
            "not_found_at": None,  # this read lists the chat
            "missed_reads": 0,
        }
        if old is not None and old.removed and old.missed_reads > 0:
            # Hidden because reads stopped listing it (not by the owner, whose
            # remove_chat leaves missed_reads at 0): TikTok lists it again.
            defaults["removed"] = False
        if chat.unread and streak.looks_like_video(chat.preview):
            defaults["awaiting_reply"] = True  # cleared by a send or by the owner
        avatar = clean_avatar(chat.avatar)
        if avatar:  # a scan that found no picture keeps the one we have
            defaults["avatar_url"] = avatar
        if uid:
            defaults["tiktok_id"] = uid
        if old is not None:
            defaults.update(_change_notice(old, chat.name, avatar, now))
        if old is None:
            if not first_read:
                defaults["is_new"] = True  # not the first read: tell the owner
            obj = Conversation.objects.create(account=account, **defaults)
            created.append(obj.pk)
            if below:
                created_below.append(obj.pk)
        else:
            for field, value in defaults.items():
                setattr(old, field, value)
            old.save()
            obj = old
        known[obj.handle] = obj
        listed.add(obj.pk)
        if obj.tiktok_id:
            by_uid[obj.tiktok_id] = obj
    if not partial:
        hide_non_chats(account)
    suggest_renames(account, now, [] if partial else created)
    if quick_check is not None:
        renamed = account.conversations.filter(
            pk__in=created_below, rename_of__streak_days__gt=0
        ).count()
        quick_check["missed"] = moved + renamed
    if partial:
        # Chats this read did not list keep their order, behind the listed ones.
        Conversation.objects.filter(account=account, removed=False).exclude(
            pk__in=listed
        ).update(position=F("position") + len(chats))
    elif chats:
        _drop_missing(account, listed)
    account.last_error = ""
    account.checked_at = now
    account.save(update_fields=["last_error", "checked_at"])
    return len(chats)


def _identifying(shared, url):
    """The picture file of `url`, or "" when there is none or 3+ chats of the
    account share it (TikTok's default picture is not evidence of anything)."""
    file = picture_file(url)
    return file if file and shared[file] <= 2 else ""


def _picture_counts(account):
    return Counter(
        picture_file(url)
        for url in account.conversations.exclude(avatar_url="").values_list(
            "avatar_url", flat=True
        )
    )


def ids_compatible(a, b):
    """False when both chats have a TikTok number and the numbers differ."""
    return not (a.tiktok_id and b.tiktok_id and a.tiktok_id != b.tiktok_id)


def _look_alikes(shared, chat, pool):
    """The chats in `pool` that may be the same person as `chat`: those with the
    same identifying picture file, and only when none has, those with the same
    non-empty last message. Chats whose TikTok numbers differ never match."""
    ok = [c for c in pool if ids_compatible(chat, c)]
    picture = _identifying(shared, chat.avatar_url)
    by_picture = [c for c in ok if picture and picture == picture_file(c.avatar_url)]
    if by_picture:
        return by_picture
    return [c for c in ok if chat.preview and c.preview == chat.preview]


def suggest_renames(account, now, created):
    """Point each chat first seen in this read (`created`) at the one older chat it
    may be a rename of. The picture decides: exactly one gone-missing chat with
    the same picture file wins, and the last message is used only when no gone
    chat shares the picture. A picture that 3+ chats of the account share is not
    evidence. The older chat must be claimed by only this one new chat, and chats
    whose TikTok numbers differ are different people. Nothing is merged: the owner
    confirms on the dashboard."""
    account.conversations.filter(rename_of__seen_at=now).update(rename_of=None)
    if not created:
        return
    gone = list(account.conversations.filter(removed=False, seen_at__lt=now))
    gone = [c for c in gone if not not_a_chat(c.handle)]
    fresh = list(account.conversations.filter(pk__in=created))
    shared = _picture_counts(account)
    matches = {}
    for new in fresh:
        matches[new.pk] = _look_alikes(shared, new, gone)
    claims = Counter(old.pk for found in matches.values() for old in found)
    for new in fresh:
        found = matches[new.pk]
        if len(found) == 1 and claims[found[0].pk] == 1:
            new.rename_of = found[0]
            new.save(update_fields=["rename_of"])


def rename_suggestions(account):
    """New chats that may be an older chat under a new name, for the owner to
    confirm: [(older chat, new chat)], the longest streak first. Each new chat
    gets `rename_reason`: "picture" when both have the same picture, else
    "message"."""
    new = account.conversations.filter(
        removed=False, rename_of__isnull=False, rename_of__removed=False
    ).select_related("rename_of")
    shared = _picture_counts(account)
    pairs = []
    for chat in new:
        old = chat.rename_of
        file = _identifying(shared, chat.avatar_url)
        same = bool(file) and file == picture_file(old.avatar_url)
        chat.rename_reason = "picture" if same else "message"
        pairs.append((old, chat))
    pairs.sort(key=lambda p: (-p[0].streak_days, p[1].pk))
    return pairs


MAX_MISSING = 20
MAX_CANDIDATES = 3


def _candidates(account, missing):
    """{pk: look-alike chats} for `missing` chats, read-only: the account's other
    chats with the same identifying picture, else the same last message."""
    skip = {m.pk for m in missing}
    others = [
        c
        for c in account.conversations.filter(removed=False).exclude(pk__in=skip)
        if not not_a_chat(c.handle)
    ]
    shared = _picture_counts(account)
    return {m.pk: _look_alikes(shared, m, others) for m in missing}


def look_alikes_for(account, missing):
    """{pk: up to 3 chats each of `missing` may have become}. Read-only, so the
    dashboard can show it on every load without creating rename suggestions."""
    found = _candidates(account, missing) if missing else {}
    return {pk: cands[:MAX_CANDIDATES] for pk, cands in found.items()}


@transaction.atomic
def not_found_candidates(account, handles):
    """For the streak chats Send now could not find in TikTok's inbox (`handles`),
    the other chats they may have become: [(missing chat, [candidates])], the
    longest streak first, at most 20 chats and 3 candidates each.

    Only the account's own non-removed chats with a streak count; other handles
    are ignored. A candidate is another own chat (never a missing one) with the
    same identifying picture file, and only when none has, the same non-empty last
    message. Chats whose TikTok numbers differ are different people. When a
    missing chat has exactly one candidate that is a new chat with no streak, no
    suggestion yet, and no other missing chat claims it, it is suggested as a
    rename so the dashboard asks the owner, but only for a missing chat the latest
    read did not list (`seen_at` older than `account.checked_at`, which `_store`
    sets to the read time). Nothing is merged here. Each missing chat also gets
    `not_found_at`, which the dashboard shows until a read lists it again, a send
    to it works, or the owner dismisses it."""
    handles = [h for h in handles if isinstance(h, str)]
    missing = list(
        account.conversations.filter(
            removed=False, streak_days__gt=0, handle__in=handles
        ).order_by("-streak_days", "pk")[:MAX_MISSING]
    )
    if not missing:
        return []
    account.conversations.filter(pk__in=[m.pk for m in missing]).update(
        not_found_at=timezone.now()
    )
    found = _candidates(account, missing)
    claims = Counter(c.pk for cands in found.values() for c in cands)
    for m in missing:
        cands = found[m.pk]
        if len(cands) != 1:
            continue
        only = cands[0]
        # A chat the latest read still listed is not gone: no suggestion for it.
        gone = account.checked_at is not None and m.seen_at < account.checked_at
        if (
            gone
            and only.is_new
            and only.streak_days == 0
            and only.rename_of_id is None
            and claims[only.pk] == 1
        ):
            only.rename_of = m
            only.save(update_fields=["rename_of"])
    return [(m, found[m.pk][:MAX_CANDIDATES]) for m in missing]


@transaction.atomic
def confirm_rename(account, pk):
    """The owner says new chat `pk` is its suggested older chat renamed: the older
    chat (with its streak and send history) takes the new name. Returns the chat,
    or None if there is no such suggestion on this account."""
    new = account.conversations.filter(pk=pk, rename_of__isnull=False).first()
    if new is None:
        return None
    return merge_chats(new.rename_of, new)


def dismiss_rename(account, pk):
    """The owner says it is not the same chat. Returns True if a suggestion was
    cleared. The pair is not suggested again: the chat stops being new, and only
    new chats are matched."""
    return (
        account.conversations.filter(pk=pk, rename_of__isnull=False).update(
            rename_of=None, is_new=False
        )
        > 0
    )


def set_streaks(account, data):
    """Apply the owner's answers from the "Which chats have a streak" page.

    `data` holds `streak-<pk>` (ticked = this chat has a streak), `days-<pk>`
    (optional), `group-<pk>` and `waiting-<pk>` per chat. When the form says
    `picker`, the ticks decide; without it (older forms) a number of days above
    zero is the streak. Only the account's own chats are touched. Raises
    ValueError (text safe to show) for a days value that isn't a whole number
    from 0 to 9999; then nothing is saved.
    """
    ticks = "picker" in data
    chats = list(account.conversations.filter(removed=False))
    for chat in chats:
        raw = (data.get(f"days-{chat.pk}") or "").strip()
        if raw and not (raw.isascii() and raw.isdigit() and len(raw) <= 4):
            raise ValueError(
                f"Streak days for {chat.name} must be a number, 0 to 9999."
            )
        days = int(raw) if raw else 0
        if ticks:
            ticked = f"streak-{chat.pk}" in data
            # Ticked without a number: keep the old count, else start at 1.
            days = (days or chat.streak_days or 1) if ticked else 0
        chat.streak_days = days
        chat.streak_manual = days > 0
        chat.is_group = f"group-{chat.pk}" in data
        chat.awaiting_reply = days > 0 and f"waiting-{chat.pk}" in data
        chat.is_new = False
    Conversation.objects.bulk_update(
        chats,
        ["streak_days", "streak_manual", "is_group", "awaiting_reply", "is_new"],
    )
    return len(chats)


def mark_streak(account, pk, has_streak):
    """Say from the chat list that one chat has a streak (or does not). A chat
    marked now starts at 1 day, or keeps the days it had; the owner can set the
    number on the picker. Returns the chat, or None if it is not this account's."""
    chat = account.conversations.filter(pk=pk, removed=False).first()
    if chat is None:
        return None
    if has_streak:
        chat.streak_days = chat.streak_days or 1
        chat.streak_manual = True
    else:
        chat.streak_days = 0
        chat.streak_manual = False
        chat.awaiting_reply = False
    chat.is_new = False
    chat.save(
        update_fields=["streak_days", "streak_manual", "awaiting_reply", "is_new"]
    )
    return chat


USERNAME = re.compile(r"[A-Za-z0-9_.]{2,24}")


def sync_label(account, raw, raw_chats):
    """Name the account after the TikTok @name the helper read while signed in.
    Returns True if the label changed. Nothing changes when `raw` is not a valid
    username, equals the handle of a chat in this read (a contact's link read by
    mistake), or is already the label of another of the owner's accounts."""
    if not isinstance(raw, str):
        return False
    name = raw.strip()
    name = name[1:] if name.startswith("@") else name
    if not USERNAME.fullmatch(name):
        return False
    label = f"@{name}"
    key = label.casefold()
    for item in raw_chats if isinstance(raw_chats, list) else []:
        handle = item.get("handle") if isinstance(item, dict) else None
        if isinstance(handle, str) and handle.strip().casefold() == key:
            return False
    taken = (
        TikTokAccount.objects.filter(owner=account.owner)
        .exclude(pk=account.pk)
        .values_list("label", flat=True)
    )
    if any(other.casefold() == key for other in taken) or account.label == label:
        return False
    account.label = label
    account.save(update_fields=["label"])
    return True


MAX_IMPORT = 1000
MAX_CHATS_PER_ACCOUNT = 5000  # rows an account can hold, however many reads


def import_chats(account, raw, changes=None, partial=False, quick_check=None):
    """Store the chat list the laptop helper read from TikTok's Messages page.

    `raw` is a list of {handle, name, preview, avatar}; `avatar` is optional and
    dropped unless it is an https link on a TikTok image host. Anything else is
    refused with a ValueError (text safe to show). The page shows no streaks, so
    none are set here; the owner ticks them on the next page. Returns the number
    of chats. `changes`, if given, collects {"from", "to"} for each known chat whose
    display name changed (at most 20). `partial` marks a read that stopped early:
    it stores the chats it lists but never hides a chat or counts a miss.
    `quick_check`, if given, is {"from": raw list index}: the read's compare check.
    It sets quick_check["missed"] to the streak chats from there down that a quick
    read would have missed; nothing that is stored changes.
    """
    if not isinstance(raw, list) or not raw:
        raise ValueError("No chats came back from TikTok.")
    if len(raw) > MAX_IMPORT:
        raise ValueError("Too many chats.")
    chats = []
    kept_from = None  # the compare index among the chats kept
    for index, item in enumerate(raw):
        if quick_check is not None and index == quick_check["from"]:
            kept_from = len(chats)
        if not isinstance(item, dict):
            raise ValueError("The chat list was not understood.")
        handle, name, preview = (
            item.get("handle"),
            item.get("name"),
            item.get("preview", ""),
        )
        if not all(isinstance(v, str) for v in (handle, name, preview)):
            raise ValueError("The chat list was not understood.")
        # PostgreSQL text cannot hold NUL; drop it so one odd name cannot fail a read
        handle, name, preview = (v.replace("\0", "") for v in (handle, name, preview))
        handle = handle.strip()[:200]
        if not handle:
            raise ValueError("The chat list was not understood.")
        if not_a_chat(handle):
            continue
        chats.append(
            Chat(
                handle,
                name.strip()[:200] or handle,
                preview.strip()[:300],
                avatar=clean_avatar(item.get("avatar", "")),
                uid=clean_uid(item.get("uid", "")),
            )
        )
    if not chats:
        raise ValueError("No chats came back from TikTok.")
    if quick_check is not None:
        # past the end of the list: nothing is below it
        quick_check["from"] = len(chats) if kept_from is None else kept_from
    # Hidden (removed) rows are not counted: they are never purged, and counting
    # them would lock an old account out of every later import.
    live = set(
        Conversation.objects.filter(account=account, removed=False).values_list(
            "handle", flat=True
        )
    )
    new = {c.handle for c in chats} - live
    if len(live) + len(new) > MAX_CHATS_PER_ACCOUNT:
        raise ValueError("This account has too many chats.")
    count = _store(account, chats, changes, partial, quick_check)
    account.connected_at = timezone.now()
    account.save(update_fields=["connected_at"])
    return count


def quick_read_plan(account):
    """What the laptop needs to read only the top of the chat list: the first
    QUICK_TOP visible chats as stored, and the handles of every streak chat. None
    (read everything) when the account is not linked, has no visible chat, or has
    more streak chats than the helper accepts."""
    if not account.linked:
        return None
    rows = list(
        account.conversations.filter(removed=False)
        .order_by("position", "pk")
        .values_list("handle", "name", "preview", "streak_days")
    )
    if not rows:
        return None
    streaks = [handle for handle, _, _, days in rows if days > 0]
    if len(streaks) > QUICK_STREAKS:
        return None
    top = [
        {"handle": handle, "name": name, "preview": preview}
        for handle, name, preview, _ in rows[:QUICK_TOP]
    ]
    return {"top": top, "streaks": streaks}


def new_chat_count(account):
    """Chats a read found that the owner has not looked at yet."""
    return account.conversations.filter(is_new=True, removed=False).count()


def remove_chat(account, pk):
    """Take a chat without a streak off the list. Returns True if it was removed,
    False if it is not this account's chat. Raises ValueError (text safe to show)
    for a chat that has a streak. The row stays, hidden, so reading TikTok again
    does not add the chat back."""
    chat = account.conversations.filter(pk=pk, removed=False).first()
    if chat is None:
        return False
    if chat.streak_days > 0:
        raise ValueError("A chat with a streak cannot be removed.")
    chat.removed = True
    chat.is_new = False
    chat.not_found_at = None
    chat.missed_reads = 0  # 0 = removed by the owner: a later read does not restore it
    chat.save(update_fields=["removed", "is_new", "not_found_at", "missed_reads"])
    return True


def dismiss_change(account, pk):
    """The owner has seen that a contact's name or picture changed. Returns False
    if it is not this account's chat."""
    return (
        account.conversations.filter(pk=pk).update(renamed_from="", renamed_at=None) > 0
    )


def dismiss_not_found(account, pk):
    """The owner dismisses "Chat not found". Returns False if it is not this
    account's chat."""
    return account.conversations.filter(pk=pk).update(not_found_at=None) > 0
