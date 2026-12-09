from django.urls import path

from . import views

app_name = 'clinico'

urlpatterns = [
    path('', views.ConsultorioView.as_view(), name='consultorio'),
    path('chamar/', views.ChamarProximoView.as_view(), name='chamar_proximo'),
    path('atender/<int:atendimento_pk>/', views.AtenderView.as_view(), name='atender'),
    path('consulta/<int:pk>/', views.ConsultaView.as_view(), name='consulta'),
    path('consulta/<int:consulta_pk>/exames/novo/', views.ExameCreateView.as_view(), name='exame_novo'),
    path(
        'consulta/<int:consulta_pk>/procedimentos/novo/',
        views.ProcedimentoCreateView.as_view(),
        name='procedimento_novo',
    ),
    path('exames/pendentes/', views.ExamesPendentesView.as_view(), name='exames_pendentes'),
    path('exames/<int:pk>/resultado/', views.ExameResultadoView.as_view(), name='exame_resultado'),
    path('exames/<int:pk>/arquivo/', views.ExameArquivoView.as_view(), name='exame_arquivo'),
    path('historico/', views.HistoricoBuscaView.as_view(), name='historico'),
    path('animal/<int:pk>/prontuario/', views.ProntuarioAnimalView.as_view(), name='prontuario'),
]
