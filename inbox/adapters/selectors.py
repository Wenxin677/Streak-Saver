"""Everything that depends on how TikTok's Messages page is built.

TikTok changes its page without notice, and none of these were checked against
the live site when this was written. When a check or a send stops working, run
`manage.py tiktok_snapshot`, look at the saved page, and fix the values here.
This is the only file that should need to change.
"""

MESSAGES_URL = "https://www.tiktok.com/messages?lang=en"
LOGIN_URL = "https://www.tiktok.com/login"

# One chat in the list on the left.
CHAT_ROW = '[data-e2e="dm-new-conversation-item"], [data-e2e="chat-list-item"]'
# Inside a row: the display name and the @name (the @name may be missing).
CHAT_NAME = '[data-e2e="dm-new-conversation-nickname"], [data-e2e="chat-nickname"]'
CHAT_HANDLE = '[data-e2e="chat-uniqueid"]'
# The scrolling box that holds the chat rows.
CHAT_LIST = (
    '[data-e2e="dm-new-conversation-list"], [data-e2e="chat-list"], [class*="ChatList"]'
)
# Inside a row: the link to the contact's profile; its @user is the stable key.
CHAT_PROFILE_LINK = 'a[href*="/@"]'
# Inside a row: the last message and its time.
CHAT_PREVIEW = '[data-e2e="chat-lastmsg"], [class*="LastMessage"], [class*="PText"]'
# The box you type in, once a chat is open.
MESSAGE_INPUT = (
    '[data-e2e="message-input-area"] [contenteditable="true"], '
    'div[contenteditable="true"]'
)
# The sticker button next to the box, and the stickers in the panel it opens.
STICKER_BUTTON = '[data-e2e="sticker-button"], [aria-label*="ticker" i]'
STICKER_ITEM = '[data-e2e="sticker-item"], [class*="Sticker"] img'
# One message bubble in the open chat; counted to confirm a send (unverified).
MESSAGE_ITEM = '[data-e2e="chat-item"], [class*="ChatItem"], [class*="MessageItem"]'

# A captcha / "verify you are human" puzzle covering the page.
CAPTCHA = (
    '#captcha-verify-container, [id*="captcha" i], [class*="captcha" i], '
    'iframe[src*="captcha"]'
)

# The cookie that says "signed in".
SESSION_COOKIE = "sessionid"
