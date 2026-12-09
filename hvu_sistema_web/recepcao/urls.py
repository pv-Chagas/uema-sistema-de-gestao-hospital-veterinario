from django.urls import path

from . import views

app_name = 'recepcao'

urlpatterns = [
    path('', views.PainelRecepcaoView.as_view(), name='painel'),
    path('agenda/', views.AgendaView.as_view(), name='agenda'),
    path('agendamentos/novo/', views.EscolherAnimalView.as_view(acao='agendar'), name='agendamento_escolher'),
    path('agendamentos/novo/<int:animal_pk>/', views.AgendamentoCreateView.as_view(), name='agendamento_novo'),
    path('agendamentos/<int:pk>/remarcar/', views.AgendamentoUpdateView.as_view(), name='agendamento_remarcar'),
    path('agendamentos/<int:pk>/cancelar/', views.AgendamentoCancelarView.as_view(), name='agendamento_cancelar'),
    path('agendamentos/horarios-ocupados/', views.HorariosOcupadosView.as_view(), name='horarios_ocupados'),
    path('chegada/', views.EscolherAnimalView.as_view(acao='chegada'), name='chegada_escolher'),
    path('chegada/<int:animal_pk>/', views.RegistrarChegadaView.as_view(), name='chegada'),
]
