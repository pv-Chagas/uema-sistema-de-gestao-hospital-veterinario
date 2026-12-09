"""Ajusta tutores e animais ao modelo usado por recepção e triagem.

A 0001 veio de feat/modulos (PR #2). Esta migração:
- guarda CPF e telefone só com dígitos;
- troca a espécie em texto livre pela lista de espécies;
- inclui o sexo "Não identificado", o peso com 3 casas e as datas de cadastro e atualização.
"""

import re
import unicodedata

import django.core.validators
import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models

import cadastros.validadores

ESPECIES = {
    'CANINA': ('canin', 'cao', 'cachorr', 'cadel'),
    'FELINA': ('felin', 'gat'),
    'EQUINA': ('equin', 'caval', 'egua', 'potr', 'jument', 'burr', 'mula'),
    'BOVINA': ('bovin', 'boi', 'vaca', 'bezerr', 'touro', 'novilh'),
    'OVINA': ('ovin', 'ovelh', 'carneir', 'cordeir'),
    'CAPRINA': ('caprin', 'cabr', 'bode'),
    'SUINA': ('suin', 'porc', 'leitao', 'leitoa'),
    'AVE': ('ave', 'canari', 'galinh', 'galo', 'papagai', 'calops', 'periquit', 'pato', 'passar'),
    'ROEDOR': ('roedor', 'hamster', 'coelh', 'porquinho', 'chinchil', 'rato', 'camundong'),
    'REPTIL': ('reptil', 'jabuti', 'tartarug', 'cobra', 'serpent', 'lagart', 'iguana'),
}


def _sem_acento(texto):
    return ''.join(c for c in unicodedata.normalize('NFD', texto) if unicodedata.category(c) != 'Mn')


def _especie(texto):
    texto = _sem_acento(texto or '').strip().lower()
    for codigo, prefixos in ESPECIES.items():
        if texto.startswith(prefixos):
            return codigo
    return 'OUTRA'


def _digitos(valor):
    return re.sub(r'\D', '', valor or '')


def normalizar_dados(apps, schema_editor):
    Tutor = apps.get_model('cadastros', 'Tutor')
    Animal = apps.get_model('cadastros', 'Animal')
    for tutor in Tutor.objects.all():
        tutor.cpf = _digitos(tutor.cpf)
        tutor.telefone = _digitos(tutor.telefone)[-11:]
        tutor.save(update_fields=['cpf', 'telefone'])
    for animal in Animal.objects.all():
        animal.especie = _especie(animal.especie)
        animal.save(update_fields=['especie'])


class Migration(migrations.Migration):
    dependencies = [
        ('cadastros', '0001_initial'),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.RunPython(normalizar_dados, migrations.RunPython.noop),
        # Tutor
        migrations.AlterField(
            model_name='tutor',
            name='cpf',
            field=models.CharField(
                help_text='Somente dígitos.',
                max_length=11,
                unique=True,
                validators=[cadastros.validadores.validar_cpf],
                verbose_name='CPF',
            ),
        ),
        migrations.AlterField(
            model_name='tutor',
            name='telefone',
            field=models.CharField(max_length=11, verbose_name='telefone'),
        ),
        migrations.AlterField(
            model_name='tutor',
            name='data_consentimento',
            field=models.DateTimeField(blank=True, null=True, verbose_name='data do consentimento'),
        ),
        migrations.AlterField(
            model_name='tutor',
            name='usuario',
            field=models.OneToOneField(
                blank=True,
                limit_choices_to={'perfil': 'TUTOR'},
                null=True,
                on_delete=django.db.models.deletion.SET_NULL,
                related_name='tutor',
                to=settings.AUTH_USER_MODEL,
                verbose_name='acesso ao portal',
            ),
        ),
        migrations.AddField(
            model_name='tutor',
            name='criado_em',
            field=models.DateTimeField(
                auto_now_add=True, default=django.utils.timezone.now, verbose_name='cadastrado em'
            ),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name='tutor',
            name='atualizado_em',
            field=models.DateTimeField(auto_now=True, verbose_name='atualizado em'),
        ),
        # Animal
        migrations.AlterField(
            model_name='animal',
            name='especie',
            field=models.CharField(
                choices=[
                    ('CANINA', 'Canina'),
                    ('FELINA', 'Felina'),
                    ('EQUINA', 'Equina'),
                    ('BOVINA', 'Bovina'),
                    ('OVINA', 'Ovina'),
                    ('CAPRINA', 'Caprina'),
                    ('SUINA', 'Suína'),
                    ('AVE', 'Ave'),
                    ('ROEDOR', 'Roedor'),
                    ('REPTIL', 'Réptil'),
                    ('OUTRA', 'Outra'),
                ],
                max_length=10,
                verbose_name='espécie',
            ),
        ),
        migrations.AlterField(
            model_name='animal',
            name='raca',
            field=models.CharField(
                blank=True, help_text='Deixe em branco se for SRD.', max_length=80, verbose_name='raça'
            ),
        ),
        migrations.AlterField(
            model_name='animal',
            name='sexo',
            field=models.CharField(
                choices=[('M', 'Macho'), ('F', 'Fêmea'), ('I', 'Não identificado')],
                max_length=1,
                verbose_name='sexo',
            ),
        ),
        migrations.AlterField(
            model_name='animal',
            name='data_nascimento',
            field=models.DateField(
                blank=True, help_text='Se não souber, deixe em branco.', null=True, verbose_name='data de nascimento'
            ),
        ),
        migrations.AlterField(
            model_name='animal',
            name='peso',
            field=models.DecimalField(
                blank=True,
                decimal_places=3,
                max_digits=7,
                null=True,
                validators=[django.core.validators.MinValueValidator(0.001)],
                verbose_name='peso (kg)',
            ),
        ),
        migrations.AddField(
            model_name='animal',
            name='criado_em',
            field=models.DateTimeField(
                auto_now_add=True, default=django.utils.timezone.now, verbose_name='cadastrado em'
            ),
            preserve_default=False,
        ),
        migrations.AddField(
            model_name='animal',
            name='atualizado_em',
            field=models.DateTimeField(auto_now=True, verbose_name='atualizado em'),
        ),
    ]
