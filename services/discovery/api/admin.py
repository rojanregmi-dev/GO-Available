from django.contrib import admin

from api.models import DiscoveryIdentity, Listing, ViewerLocation


@admin.register(Listing)
class ListingAdmin(admin.ModelAdmin):
    list_display = ("title", "mode", "user_id", "starts_at", "ends_at", "closed_at")
    search_fields = ("title", "place", "user_id")
    readonly_fields = ("id", "created_at", "updated_at")


@admin.register(ViewerLocation)
class ViewerLocationAdmin(admin.ModelAdmin):
    list_display = ("user_id", "latitude", "longitude", "radius_meters", "updated_at")
    readonly_fields = ("updated_at",)


@admin.register(DiscoveryIdentity)
class DiscoveryIdentityAdmin(admin.ModelAdmin):
    list_display = ("user_id", "supabase_user_id", "created_at")
    readonly_fields = ("created_at",)
