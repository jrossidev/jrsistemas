"""Inventaria associações locais de um ZIP de orçamentos."""
import argparse
import json
import subprocess
import sys
import zipfile
from collections import Counter
from pathlib import Path

from avaliar_orcamentos import carregar_arquivo
from services.orcamento_leitura import extrair_orcamento
from services.uses_ia import associar

FORMATOS = {'.pdf', '.jpg', '.jpeg', '.png'}


def avaliar_zip(caminho):
    descricoes = {}
    documentos = falhas = 0
    with zipfile.ZipFile(caminho) as arquivo:
        for info in arquivo.infolist():
            extensao = Path(info.filename).suffix.lower()
            if info.is_dir() or extensao not in FORMATOS:
                continue
            documentos += 1
            try:
                origem = carregar_arquivo(arquivo.read(info), extensao)
                leitura = extrair_orcamento(origem.get('text', ''), origem)
                for item in leitura['items']:
                    nome = item['name']
                    if nome not in descricoes:
                        sugestao = associar(nome)
                        descricoes[nome] = {
                            'original': nome,
                            'codigo': (sugestao or {}).get('code'),
                            'cadastro': (sugestao or {}).get('description'),
                            'metodo': (sugestao or {}).get('method', 'sem associacao'),
                            'ocorrencias': 0,
                        }
                    descricoes[nome]['ocorrencias'] += 1
            except (OSError, ValueError, RuntimeError, subprocess.SubprocessError, zipfile.BadZipFile):
                falhas += 1
    return documentos, falhas, list(descricoes.values())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('zip', type=Path, help='ZIP local com PDF e imagens')
    parser.add_argument('--detalhes', type=Path, help='Novo JSON local com descrições para revisão')
    args = parser.parse_args()
    documentos, falhas, descricoes = avaliar_zip(args.zip)
    metodos = Counter(d['metodo'] for d in descricoes)
    print(f'Documentos {documentos} | falhas de leitura {falhas}')
    print(f'Descrições distintas {len(descricoes)}')
    for metodo, quantidade in sorted(metodos.items()):
        print(f'{metodo}: {quantidade}')
    if args.detalhes:
        with args.detalhes.open('x', encoding='utf-8') as saida:
            json.dump(descricoes, saida, ensure_ascii=False, indent=2)
        print('Detalhes gravados no arquivo local indicado.')
    return 1 if falhas else 0


if __name__ == '__main__':
    sys.exit(main())
