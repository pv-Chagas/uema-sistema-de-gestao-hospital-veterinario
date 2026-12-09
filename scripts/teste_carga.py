#!/usr/bin/env python3
"""Teste de carga simples (RNF03): N usuários simultâneos navegando pelo sistema.

Usa só a biblioteca padrão. Cada usuário virtual faz login e percorre páginas em sequência aleatória,
com uma pausa entre cliques. No fim, mostra tempo médio, p95 e máximo por página e o total de erros.

Exemplo (com `manage.py seed` aplicado no banco do servidor):
    python scripts/teste_carga.py --url http://127.0.0.1:8000 --senha 'Hvu@Teste2026' --usuarios 50 --duracao 60
"""

import argparse
import http.cookiejar
import random
import re
import statistics
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from collections import defaultdict

PERFIS = {
    'recepcao': ['/recepcao/', '/recepcao/agenda/', '/triagem/fila/', '/cadastros/tutores/', '/cadastros/animais/'],
    'veterinario': ['/clinico/', '/triagem/fila/', '/triagem/', '/internacao/', '/clinico/historico/', '/vacinacao/'],
    'tecnico': ['/triagem/', '/triagem/fila/?parcial=1', '/clinico/exames/pendentes/', '/internacao/', '/vacinacao/'],
    'direcao': ['/relatorios/', '/relatorios/periodo/', '/escalas/'],
}


class UsuarioVirtual(threading.Thread):
    def __init__(self, base, email, senha, paginas, fim, pausa, resultados, trava):
        super().__init__(daemon=True)
        self.base, self.email, self.senha = base, email, senha
        self.paginas, self.fim, self.pausa = paginas, fim, pausa
        self.resultados, self.trava = resultados, trava
        self.cookies = http.cookiejar.CookieJar()
        self.abrir = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(self.cookies)).open

    def registrar(self, nome, inicio, ok):
        with self.trava:
            self.resultados[nome].append((time.perf_counter() - inicio, ok))

    def requisitar(self, nome, caminho, dados=None):
        inicio = time.perf_counter()
        try:
            corpo = urllib.parse.urlencode(dados).encode() if dados else None
            pedido = urllib.request.Request(self.base + caminho, data=corpo, headers={'Referer': self.base + caminho})
            with self.abrir(pedido, timeout=30) as resposta:
                texto = resposta.read().decode('utf-8', 'replace')
                ok = resposta.status == 200
        except (urllib.error.URLError, TimeoutError):
            texto, ok = '', False
        self.registrar(nome, inicio, ok)
        return texto

    def entrar(self):
        pagina = self.requisitar('login (GET)', '/contas/entrar/')
        token = re.search(r'name="csrfmiddlewaretoken" value="([^"]+)"', pagina)
        if not token:
            return False
        destino = self.requisitar(
            'login (POST)',
            '/contas/entrar/',
            {'csrfmiddlewaretoken': token.group(1), 'username': self.email, 'password': self.senha},
        )
        return 'Sair' in destino

    def run(self):
        if not self.entrar():
            self.registrar('login falhou', time.perf_counter(), False)
            return
        while time.time() < self.fim:
            caminho = random.choice(self.paginas)
            self.requisitar(caminho, caminho)
            time.sleep(random.uniform(0.5, 1.5) * self.pausa)


def percentil(valores, p):
    ordenados = sorted(valores)
    return ordenados[min(len(ordenados) - 1, int(round(p / 100 * (len(ordenados) - 1))))]


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--url', default='http://127.0.0.1:8000')
    parser.add_argument('--senha', required=True, help='Senha dos usuários <perfil>@demo.hvu')
    parser.add_argument('--usuarios', type=int, default=50)
    parser.add_argument('--duracao', type=int, default=60, help='segundos')
    parser.add_argument('--pausa', type=float, default=1.0, help='pausa média entre cliques, em segundos')
    parser.add_argument('--limite', type=float, default=3.0, help='tempo máximo aceitável (RNF03), em segundos')
    args = parser.parse_args()

    resultados, trava = defaultdict(list), threading.Lock()
    fim = time.time() + args.duracao
    perfis = list(PERFIS)
    usuarios = [
        UsuarioVirtual(
            args.url.rstrip('/'),
            f'{perfis[i % len(perfis)]}@demo.hvu',
            args.senha,
            PERFIS[perfis[i % len(perfis)]],
            fim,
            args.pausa,
            resultados,
            trava,
        )
        for i in range(args.usuarios)
    ]
    print(f'{args.usuarios} usuários simultâneos por {args.duracao}s em {args.url} ...')
    for usuario in usuarios:
        usuario.start()
        time.sleep(0.05)  # entrada escalonada, como num início de expediente
    for usuario in usuarios:
        usuario.join()

    total = erros = 0
    acima = 0
    print(f'\n{"Página":<34}{"req.":>6}{"erros":>7}{"média":>9}{"p95":>9}{"máx.":>9}')
    for nome in sorted(resultados):
        tempos = [t for t, _ in resultados[nome]]
        falhas = sum(1 for _, ok in resultados[nome] if not ok)
        total += len(tempos)
        erros += falhas
        acima += sum(1 for t in tempos if t > args.limite)
        print(
            f'{nome:<34}{len(tempos):>6}{falhas:>7}{statistics.mean(tempos):>8.3f}s'
            f'{percentil(tempos, 95):>8.3f}s{max(tempos):>8.3f}s'
        )
    todos = [t for lista in resultados.values() for t, _ in lista]
    print(
        f'\nTotal: {total} requisições, {erros} erros, p95 geral {percentil(todos, 95):.3f}s, '
        f'{acima} acima de {args.limite:.0f}s.'
    )
    raise SystemExit(1 if erros or acima else 0)


if __name__ == '__main__':
    main()
