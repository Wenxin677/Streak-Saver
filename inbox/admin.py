from django.contrib import admin

from inbox.models import Conversation, TikTokAccount


@admin.register(TikTokAccount)
class TikTokAccountAdmin(admin.ModelAdmin):
    list_display = ("owner", "label", "connected_at", "checked_at", "last_error")


admin.site.register(Conversation)
