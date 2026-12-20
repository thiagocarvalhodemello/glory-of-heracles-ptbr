# Glory of Heracles (USA) — Tradução PT-BR (v5.1)

**Tradução completa para Português do Brasil (PT-BR)** de **Glory of Heracles** (Nintendo DS — versão americana).  
**Créditos:** Traduções: TheNobre

> **Download do Patch:** acesse a aba [**Releases**](https://github.com/thiagocarvalhodemello/glory-of-heracles-ptbr/releases/latest) para baixar o arquivo `.xdelta` ou o pacote completo `.zip`.

---

## Resumo da Tradução

| Item | Status |
|---|---|
| **Textos traduzidos** | **17.067 / 17.067 (100%)** — 0 erros de validação |
| **Acentuação PT-BR** | Fonte ARM9 8×12 expandida com **`Ã, Õ, ã, õ`** (`0xB9..0xBC`) + todos os acentos latinos |
| **Gráficos redesenhados** | **22 folhas/subarquivos** (Tela de Título, Créditos, Game Over, Menus de Campo/Batalha/IA/Opções/Glossário/Lojas/Salvar/Diálogo) + **389 entradas de tilemap** descompartilhadas em `BUI sub[98]` |
| **Banner Nintendo DS** | Traduzido nos 6 idiomas (`Glory of Heracles / Tradução: PT-BR / Traduções: TheNobre`), ícone original preservado, CRC-16 `0x59DF` |
| **Compatibilidade** | MelonDS, DeSmuME e hardware real (flashcards / TWiLightMenu++ em DS / DSi / 3DS) |

---

## Detalhamento dos Textos (11 Tabelas TSV + ARM9)

| Arquivo no Jogo | Tabela no Repositório | Entradas | Conteúdo |
|---|---|---:|---|
| `data/scripts/SCEDIC.eng` | [`translations/scedic.tsv`](translations/scedic.tsv) | 12.736 | Diálogos da história, NPCs, cenas, lojas, tutoriais e eventos |
| `data/serene/itemdata.eng` | [`translations/itemdata.tsv`](translations/itemdata.tsv) | 1.143 | Nomes (≤ 16 chars) e descrições de todos os itens, armas e armaduras |
| `ARM9` (ponteiros) | [`translations/arm9_ptrs.tsv`](translations/arm9_ptrs.tsv) | 1.076 | Menus de batalha, magias, técnicas, passivas, sistema e logs |
| `data/serene/monsdata_e.bin` | [`translations/monsdata.tsv`](translations/monsdata.tsv) | 659 | Nomes de todos os monstros e chefes |
| `data/flash/DataDictionary.eng` | [`translations/datadictionary.tsv`](translations/datadictionary.tsv) | 451 | Glossário / Enciclopédia completa (quebra ajustada ≤ 35 chars/linha) |
| `ARM9` (locais) | [`translations/arm9_locations.tsv`](translations/arm9_locations.tsv) | 275 | Cidades, masmorras e regiões |
| `data/bui/UI_Mess.arc` | [`translations/ui_mess.tsv`](translations/ui_mess.tsv) | 236 | Opções, descrições de Ajuste IA, avisos de batalha, lojas e coleção |
| `data/flash/staffroll.eng` | [`translations/staffroll.tsv`](translations/staffroll.tsv) | 189 | Cargos e seções dos créditos finais |
| `data/bui/BUI_DATA.arc` | [`translations/bui_texts.tsv`](translations/bui_texts.tsv) | 154 | Os 3 tutoriais interativos e textos externos de áreas |
| `data/flash/EOS_DATA.arc` | [`translations/eos_texts.tsv`](translations/eos_texts.tsv) | 100 | Instruções dos minigames de reforço, tela de nome, glossário e salvar |
| `ARM9` (recordes/treino) | `tools/build_rom.py` (`0x135220`) | 29 | Minigames de Recordes/Treino e nomes extras do grupo/Ninfas |
| `ARM9` (mapa-múndi) | [`translations/arm9_worldmap.tsv`](translations/arm9_worldmap.tsv) | 19 | Nomes das regiões na tela superior do mapa-múndi |
| **Total** | | **17.067** | **100,0% traduzido** |

---

## ROM Base Necessária

O patch `.xdelta` deve ser aplicado **exclusivamente** sobre a ROM americana original limpa:

- **Arquivo:** `Glory of Heracles (USA).nds`
- **Tamanho:** `134.217.728` bytes (128 MB)
- **CRC32:** `335B5C8E`
- **MD5:** `079F4C1FBDF8A7FDC4F0B8F95AC36C8E`
- **SHA-1:** `6FAEAF2A2ABB156225691CBBAD51159AAA754DA6`

---

## Como Aplicar o Patch (`.xdelta`)

### Opção 1 — DeltaPatcher (Recomendado)
1. Baixe `Glory_of_Heracles_USA_PTBR.xdelta` na página de [**Releases**](https://github.com/thiagocarvalhodemello/glory-of-heracles-ptbr/releases/latest).
2. Abra o **DeltaPatcher** (Windows / Linux / macOS).
3. Em **Original file**, selecione `Glory of Heracles (USA).nds`.
4. Em **XDelta patch**, selecione `Glory_of_Heracles_USA_PTBR.xdelta`.
5. Clique em **Apply patch**.

### Opção 2 — xdelta UI
1. Na aba **Apply Patch**, selecione:
   - **Patch:** `Glory_of_Heracles_USA_PTBR.xdelta`
   - **Source File:** `Glory of Heracles (USA).nds`
   - **Output File:** `Glory of Heracles (USA) [PT-BR].nds`
2. Clique em **Patch**.

### Opção 3 — Linha de comando (`xdelta3`)
```bash
xdelta3 -d -s "Glory of Heracles (USA).nds" "Glory_of_Heracles_USA_PTBR.xdelta" "Glory of Heracles (USA) [PT-BR].nds"
```

---

## Como Compilar a Partir do Código-Fonte

Coloque sua cópia original de `Glory of Heracles (USA).nds` na raiz do repositório e execute:

```bash
pip install ndspy pillow
python tools/validate_tsv.py translations/*.tsv
python tools/build_rom.py
python tools/verify_rom.py
```

A ROM compilada será gerada em `build/Glory of Heracles (USA) [PT-BR].nds` e verificada integralmente (`verify_rom.py` testa round-trip de todas as tabelas, glifos da fonte, gráficos e CRC-16 do banner).

---

## Histórico de Versões

- **v5.1:** Redesenhados em altura total (24px / 3 linhas) e descompartilhados no tilemap de `BUI sub[98]` todos os botões de confirmação de batalha e menus em `BUI[110]` (`(B) Não`, `(A) Sim`, `Equipar`) e `BUI[122]` (`Sim`, `Não`, `Cancelar`), removendo rastros do fundo antigo e ampliando a legibilidade.
- **v5.0:** Correção de 173 entradas de tilemaps compartilhados/espelhados em `BUI sub[98]` para `BUI[88]` (`Cura`, `Audaz`, `Cautela`, `Magia`, `Técnicas`, `(Y) Ajuste IA`), `BUI[89]` (`Tipo IA`, `Papel`, `Estilo`, `Foco`), `BUI[119]` (`Itens`, `Fugir`, `Magia`, `Técnicas`, `Esperar`) e `BUI[134]` (`(A) Equipar`, `Detalhado`, `Limpar`); ajustes de cabeçalhos (`Prep. Combate`) e quebra de linha das descrições de Ajuste IA em `ui_mess.tsv`.
- **v4.0:** Botões de diálogo `(B) Não / (A) Sim` no ARM9 (`0x12A2A0`) e 29 nomes de Recordes/Treino e Ninfas (`0x135220..0x135A20`).
- **v3.0:** Botões/cabeçalhos de Registro e Dicas de Batalha (`Histórico`, `Dica`, `HISTORICO`, `DICA BATALHA`), 147 nomes de itens encurtados (≤ 16 chars) e 231 verbetes do Glossário re-quebrados (≤ 35 chars/linha).
- **v2.0:** +509 textos ocultos (`UI_Mess.arc`, `EOS_DATA.arc`, `BUI_DATA.arc`, mapa-múndi no ARM9) e +18 folhas gráficas de interface redesenhadas.
- **v1.0:** Tradução completa de `SCEDIC`, `itemdata`, `arm9_ptrs`, `monsdata`, `DataDictionary`, `arm9_locations` e `staffroll`; patch de fonte 8×12 (`Ã, Õ, ã, õ`); tela de título, créditos (`Traduções: TheNobre`), Game Over e banner DS.

---

## Aviso Legal

Este repositório contém **apenas** scripts de tradução, tabelas de texto traduzidas e documentação. **Nenhuma ROM comercial ou arquivo protegido por direitos autorais é distribuído aqui.** Você deve possuir sua própria cópia original de *Glory of Heracles (USA)* para aplicar o patch.
