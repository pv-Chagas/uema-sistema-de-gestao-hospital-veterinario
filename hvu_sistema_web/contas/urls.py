from django.urls import path

from . import views

app_name = 'contas'

urlpatterns = [
    path('entrar/', views.LoginView.as_view(), name='login'),
    path('sair/', views.LogoutView.as_view(), name='logout'),
    path('minha-senha/', views.MinhaSenhaView.as_view(), name='minha_senha'),
    path('usuarios/', views.UsuarioListView.as_view(), name='usuarios'),
    path('usuarios/novo/', views.UsuarioCreateView.as_view(), name='usuario_novo'),
    path('usuarios/<int:pk>/', views.UsuarioDetailView.as_view(), name='usuario_detalhe'),
    path('usuarios/<int:pk>/editar/', views.UsuarioUpdateView.as_view(), name='usuario_editar'),
    path('usuarios/<int:pk>/situacao/', views.UsuarioSituacaoView.as_view(), name='usuario_situacao'),
    path('usuarios/<int:pk>/senha/', views.UsuarioSenhaView.as_view(), name='usuario_senha'),
]
