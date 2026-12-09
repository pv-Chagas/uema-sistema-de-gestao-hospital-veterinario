from django.urls import path

from . import views

app_name = 'relatorios'

urlpatterns = [
    path('', views.PainelView.as_view(), name='painel'),
    path('periodo/', views.RelatorioView.as_view(), name='periodo'),
]
