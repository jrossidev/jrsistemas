# Leitura de orçamentos

O leitor usa texto e posições das colunas do PDF. Páginas sem texto e imagens são lidas pelo Tesseract local, com os dados de idioma português. Nenhum arquivo é enviado a um serviço de OCR externo.

## Verificação local

```powershell
python backend/avaliar_orcamentos.py
python -m unittest discover -s backend -p test_orcamento_leitura.py
```

O arquivo `backend/orcamento_exemplos.json` contém documentos privados e fica fora do Git. Cada pessoa deve preparar o próprio conjunto local antes de rodar a avaliação completa.

Para avaliar documentos próprios, use `--manifesto caminho.json`. O manifesto contém o caminho local do ZIP em `zip` e um objeto `labels` com os índices dos arquivos na ordem do ZIP. Cada gabarito aceita `plate`, `supplier`, `total`, `count`, `review` e verificações de `items` com `name`, `qty` e `price`.

O manifesto local padrão fica em `logs/orcamento-avaliacao/manifesto.json`. O comando `--preparar` extrai os textos novamente quando não há cache. `--inventario` mostra o estado de cada arquivo. Guarde manifesto, textos e documentos em local privado, fora dos commits.

O OCR exige Tesseract instalado localmente e os idiomas `por` e `eng`. Os PDFs com texto precisam de `pdfplumber`. Fotos manuscritas, totais divergentes, campos ausentes e associações incertas devem ser conferidos na tela antes de criar a O.S.

No Windows, o leitor pode consultar também o OCR local em português para recuperar tabelas e itens de cortesia. A leitura complementar exige revisão dos valores. Se estiver indisponível, o leitor continua com o Tesseract.

Abra a tela pelo servidor em `localhost` ou `127.0.0.1` para importar documentos. A importação fica restrita à mesma origem local. O catálogo é carregado do arquivo privado `backend/catalogs/uses_pecas_servicos.csv` quando disponível.

Os testes usam apenas o leitor e requisições isoladas. A criação de O.S. e o robô do USES ficam fora da avaliação.
