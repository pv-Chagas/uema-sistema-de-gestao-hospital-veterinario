from django.urls import path

from . import views

app_name = 'triagem'

urlpatterns = [
    path('', views.AguardandoTriagemView.as_view(), name='aguardando'),
    path('atendimento/<int:atendimento_pk>/', views.TriagemCreateView.as_view(), name='triar'),
    path('<int:pk>/reclassificar/', views.TriagemUpdateView.as_view(), name='reclassificar'),
    path('fila/', views.FilaView.as_view(), name='fila'),
]
