from django.urls import path

from . import views

app_name = 'internacao'

urlpatterns = [
    path('', views.InternadosView.as_view(), name='lista'),
    path('consulta/<int:consulta_pk>/internar/', views.InternarView.as_view(), name='internar'),
    path('<int:pk>/', views.InternacaoDetailView.as_view(), name='detalhe'),
    path('<int:pk>/evolucao/', views.EvolucaoCreateView.as_view(), name='evolucao'),
    path('<int:pk>/alta/', views.AltaView.as_view(), name='alta'),
]
