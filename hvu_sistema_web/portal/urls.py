from django.urls import path

from . import views

app_name = 'portal'

urlpatterns = [
    path('', views.MeusAnimaisView.as_view(), name='inicio'),
    path('animal/<int:pk>/', views.AnimalPortalView.as_view(), name='animal'),
    path('exame/<int:pk>/arquivo/', views.ExameArquivoPortalView.as_view(), name='exame_arquivo'),
    path('meus-dados/', views.MeusDadosView.as_view(), name='meus_dados'),
    path('solicitacoes/', views.SolicitacoesView.as_view(), name='solicitacoes'),
    path('solicitacoes/<int:pk>/', views.ResponderSolicitacaoView.as_view(), name='responder'),
]
