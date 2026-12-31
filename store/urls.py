from django.urls import path
from . import views

app_name = 'store'

urlpatterns = [
    # ===== AI STYLIST =====
    path('stylist/', views.ai_stylist, name='ai_stylist'),
    path('fitting-room/', views.fitting_room, name='fitting_room'),
    path('api/stylist/', views.ai_stylist_api, name='stylist_api'),

    # ===== LEATHER CARE =====
    path('care/', views.leather_care, name='leather_care'),  

    # ===== STORE VIEWS =====
    path('', views.home, name='home'),
    path('shop/', views.product_list, name='product_list'),
    # Product sub-resources must come BEFORE the <id>/<slug> detail route,
    # otherwise the slug converter swallows "try-on"/"on-model" and 404s.
    path('product/<int:product_id>/try-on/', views.tryon_create, name='tryon'),
    path('product/<int:product_id>/on-model/', views.mannequin_tryon, name='mannequin_tryon'),
    path('product/<int:id>/<slug:slug>/', views.product_detail, name='product_detail'),
    path('contact/', views.contact, name='contact'),
    path('about/', views.about, name='about'),
    path('maison/', views.maison, name='maison'),

    # ===== API ENDPOINTS =====
    path('api/search/', views.search_autocomplete, name='search_api'),
    path('api/newsletter/subscribe/', views.newsletter_subscribe, name='newsletter_api'),
    path('favorite/<int:product_id>/', views.toggle_favorite, name='toggle_favorite'),
    path('wishlist/', views.wishlist, name='wishlist'),
    path('stock-alert/<int:product_id>/', views.stock_alert_subscribe, name='stock_alert'),

    # ===== CATEGORIES (LAST) =====
    path('<slug:category_slug>/', views.product_list, name='product_list_by_category'),


]