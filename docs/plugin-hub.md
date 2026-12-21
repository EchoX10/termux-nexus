# NEXUS Plugin Hub

## Estrutura de um pacote

O NEXUS aceita plugins em arquivos ZIP. O arquivo `plugin.json` deve ficar na raiz do ZIP:

```text
meu-plugin/
├── plugin.json
├── main.py
├── requirements.txt
└── README.md
```

Exemplo de `plugin.json`:

```json
{
  "id": "meu-plugin",
  "name": "Meu Plugin",
  "version": "1.0.0",
  "description": "Exemplo de extensão para o NEXUS",
  "author": "Seu nome",
  "entrypoint": "main.py",
  "permissions": [],
  "update_url": "https://exemplo.com/meu-plugin.zip"
}
```

O identificador deve conter de 2 a 48 caracteres: letras minúsculas, números, hífen ou sublinhado. O campo `entrypoint` é opcional. `update_url` deve apontar para um ZIP HTTPS que contenha o mesmo identificador.

## Catálogo remoto

O catálogo é um arquivo JSON HTTPS com a propriedade `plugins`:

```json
{
  "plugins": [
    {
      "id": "meu-plugin",
      "name": "Meu Plugin",
      "version": "1.0.0",
      "description": "Descrição curta",
      "download_url": "https://exemplo.com/meu-plugin.zip"
    }
  ]
}
```

No Plugin Hub, escolha **Abrir catálogo** e informe a URL HTTPS do JSON.

## Segurança

- Instalar/importar não executa o plugin.
- ZIPs têm limites de tamanho e são rejeitados se contiverem caminhos de extração inseguros ou links simbólicos.
- URLs de catálogo, pacote e atualização precisam usar HTTPS.
- Dependências são exibidas e exigem confirmação antes da instalação.
- Executar um plugin exige ativação e confirmação explícita.
- Plugins executados têm as permissões do próprio Termux. O Plugin Hub não é um sandbox; revise o código e a origem antes de executar.
- Backups são criados antes de substituir ou remover um plugin.
