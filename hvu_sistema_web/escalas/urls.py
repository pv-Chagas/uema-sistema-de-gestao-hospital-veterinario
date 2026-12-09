from django.urls import path

from . import views

app_name = 'escalas'

urlpatterns = [
    path('', views.SemanaView.as_view(), name='semana'),
    path('nova/', views.EscalaCreateView.as_view(), name='nova'),
    path('<int:pk>/remover/', views.EscalaDeleteView.as_view(), name='remover'),
    path('copiar/', views.CopiarSemanaView.as_view(), name='copiar'),
]
