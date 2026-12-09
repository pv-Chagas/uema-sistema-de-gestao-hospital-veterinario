from django.urls import path

from . import views

app_name = 'vacinacao'

urlpatterns = [
    path('', views.DosesAVencerView.as_view(), name='doses'),
    path('animal/<int:animal_pk>/vacina/', views.VacinacaoCreateView.as_view(), name='vacina_nova'),
    path('animal/<int:animal_pk>/teste/', views.TesteRapidoCreateView.as_view(), name='teste_novo'),
]
