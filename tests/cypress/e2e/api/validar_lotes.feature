# language: pt
@lotes
Funcionalidade: Validar lotes por perfil

  @perfis_lotes @perfil_coordenador_logistica
  Cenario: Consultar lotes com perfil COORDENADOR_LOGISTICA
    Quando consulto lotes com perfil "COORDENADOR_LOGISTICA"
    Entao lotes retorna listagem paginada valida

  @perfis_lotes @perfil_coordenador_codae_dilog_logistica
  Cenario: Consultar lotes com perfil COORDENADOR_CODAE_DILOG_LOGISTICA
    Quando consulto lotes com perfil "COORDENADOR_CODAE_DILOG_LOGISTICA"
    Entao lotes retorna listagem paginada valida

  @perfis_lotes @perfil_coordenador_supervisao_nutricao
  Cenario: Consultar lotes com perfil COORDENADOR_SUPERVISAO_NUTRICAO
    Quando consulto lotes com perfil "COORDENADOR_SUPERVISAO_NUTRICAO"
    Entao lotes retorna listagem paginada valida

  @perfis_lotes @perfil_dilog_cronograma
  Cenario: Consultar lotes com perfil DILOG_CRONOGRAMA
    Quando consulto lotes com perfil "DILOG_CRONOGRAMA"
    Entao lotes retorna listagem paginada valida

  @perfis_lotes @perfil_dilog_qualidade
  Cenario: Consultar lotes com perfil DILOG_QUALIDADE
    Quando consulto lotes com perfil "DILOG_QUALIDADE"
    Entao lotes retorna listagem paginada valida

  @perfis_lotes @perfil_abastecimento
  Cenario: Consultar lotes com perfil ABASTECIMENTO
    Quando consulto lotes com perfil "ABASTECIMENTO"
    Entao lotes retorna listagem paginada valida

  @perfis_lotes @perfil_diretor_ue
  Cenario: Consultar lotes com perfil DIRETOR_UE
    Quando consulto lotes com perfil "DIRETOR_UE"
    Entao lotes retorna listagem paginada valida

  @perfis_lotes @perfil_codae
  Cenario: Consultar lotes com perfil CODAE
    Quando consulto lotes com perfil "CODAE"
    Entao lotes retorna listagem paginada valida

  @perfis_lotes @perfil_gpcodae
  Cenario: Consultar lotes com perfil GPCODAE
    Quando consulto lotes com perfil "GPCODAE"
    Entao lotes retorna listagem paginada valida

  @perfis_lotes @perfil_dre
  Cenario: Consultar lotes com perfil DRE
    Quando consulto lotes com perfil "DRE"
    Entao lotes retorna listagem paginada valida

  @perfis_lotes @perfil_classificacoes_dieta
  Cenario: Consultar lotes com perfil CLASSIFICACOES_DIETA
    Quando consulto lotes com perfil "CLASSIFICACOES_DIETA"
    Entao lotes retorna listagem paginada valida

  @perfis_lotes @perfil_usuario_escola_cei_admin
  Cenario: Consultar lotes com perfil USUARIO_ESCOLA_CEI_ADMIN
    Quando consulto lotes com perfil "USUARIO_ESCOLA_CEI_ADMIN"
    Entao lotes retorna listagem paginada valida

  @perfis_lotes @perfil_medicao
  Cenario: Consultar lotes com perfil MEDICAO
    Quando consulto lotes com perfil "MEDICAO"
    Entao lotes retorna listagem paginada valida

  @perfis_lotes @perfil_distribuidor
  Cenario: Consultar lotes com perfil DISTRIBUIDOR
    Quando consulto lotes com perfil "DISTRIBUIDOR"
    Entao lotes retorna listagem paginada valida

  @perfis_lotes @perfil_emef
  Cenario: Consultar lotes com perfil EMEF
    Quando consulto lotes com perfil "EMEF"
    Entao lotes retorna listagem paginada valida

  @perfis_lotes @perfil_cemei
  Cenario: Consultar lotes com perfil CEMEI
    Quando consulto lotes com perfil "CEMEI"
    Entao lotes retorna listagem paginada valida

  @perfis_lotes @perfil_cei
  Cenario: Consultar lotes com perfil CEI
    Quando consulto lotes com perfil "CEI"
    Entao lotes retorna listagem paginada valida

  @perfis_lotes @perfil_cci
  Cenario: Consultar lotes com perfil CCI
    Quando consulto lotes com perfil "CCI"
    Entao lotes retorna listagem paginada valida

  @perfis_lotes @perfil_dilog_diretoria
  Cenario: Consultar lotes com perfil DILOG_DIRETORIA
    Quando consulto lotes com perfil "DILOG_DIRETORIA"
    Entao lotes retorna listagem paginada valida

  @perfis_lotes @perfil_administrador_empresa
  Cenario: Consultar lotes com perfil ADMINISTRADOR_EMPRESA
    Quando consulto lotes com perfil "ADMINISTRADOR_EMPRESA"
    Entao lotes retorna listagem paginada valida

  @perfil_medicao
  Cenario: Consultar detalhe de lote
    Quando consulto detalhe de lote existente com perfil "MEDICAO"
    Entao o detalhe de lote corresponde ao UUID solicitado

  @perfil_medicao
  Esquema do Cenario: Consultar ou atualizar lote inexistente
    Quando executo "<metodo>" em lote inexistente com perfil "MEDICAO"
    Entao lotes retorna status 404
    Exemplos:
      | metodo |
      | GET |
      | PUT |
      | PATCH |

  @perfil_medicao
  Cenario: Bloquear exclusao de lote
    Quando executo "DELETE" em lote inexistente com perfil "MEDICAO"
    Entao lotes retorna status 401

  @perfil_medicao
  Cenario: Rejeitar cadastro de lote incompleto
    Quando cadastro lote sem campos obrigatorios com perfil "MEDICAO"
    Entao lotes informa os campos obrigatorios

  Esquema do Cenario: Exigir autenticacao para consultar lotes
    Quando consulto lotes com autenticacao "<acesso>"
    Entao lotes retorna status 401
    Exemplos:
      | acesso |
      | ausente |
      | invalida |

  Esquema do Cenario: Consultar lotes vinculados a instituicao
    Quando consulto meus lotes vinculados com perfil "<perfil>"
    Entao meus lotes vinculados retorna lista valida
    Exemplos:
      | perfil |
      | DRE |
      | ADMINISTRADOR_EMPRESA |
