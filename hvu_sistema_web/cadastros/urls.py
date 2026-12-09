from django.urls import path

from . import views

app_name = 'cadastros'

urlpatterns = [
    path('tutores/', views.TutorListView.as_view(), name='tutores'),
    path('tutores/novo/', views.TutorCreateView.as_view(), name='tutor_novo'),
    path('tutores/<int:pk>/', views.TutorDetailView.as_view(), name='tutor_detalhe'),
    path('tutores/<int:pk>/editar/', views.TutorUpdateView.as_view(), name='tutor_editar'),
    path('tutores/<int:tutor_pk>/animais/novo/', views.AnimalCreateView.as_view(), name='animal_novo'),
    path('animais/', views.AnimalListView.as_view(), name='animais'),
    path('animais/<int:pk>/', views.AnimalDetailView.as_view(), name='animal_detalhe'),
    path('animais/<int:pk>/editar/', views.AnimalUpdateView.as_view(), name='animal_editar'),
    path('importar/', views.ImportacaoView.as_view(), name='importar'),
    path('importar/modelo.csv', views.modelo_importacao, name='importar_modelo'),
]
