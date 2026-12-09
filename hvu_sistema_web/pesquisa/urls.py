from django.urls import path

from . import views

app_name = 'pesquisa'

urlpatterns = [
    path('', views.ExportacoesView.as_view(), name='lista'),
    path('nova/', views.SolicitarView.as_view(), name='nova'),
    path('<int:pk>/decidir/', views.DecidirView.as_view(), name='decidir'),
    path('<int:pk>/baixar/', views.BaixarView.as_view(), name='baixar'),
]
