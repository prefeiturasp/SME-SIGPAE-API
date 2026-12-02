# language: pt
@lotes_simples
Funcionalidade: Validar lotes simples por perfil

  @perfis_lotes_simples @perfil_coordenador_logistica
  Cenario: Consultar lotes simples com perfil COORDENADOR_LOGISTICA
    Quando consulto lotes simples com perfil "COORDENADOR_LOGISTICA"
    Entao lotes simples retorna listagem paginada valida

  @perfis_lotes_simples @perfil_coordenador_codae_dilog_logistica
  Cenario: Consultar lotes simples com perfil COORDENADOR_CODAE_DILOG_LOGISTICA
    Quando consulto lotes simples com perfil "COORDENADOR_CODAE_DILOG_LOGISTICA"
    Entao lotes simples retorna listagem paginada valida

  @perfis_lotes_simples @perfil_coordenador_supervisao_nutricao
  Cenario: Consultar lotes simples com perfil COORDENADOR_SUPERVISAO_NUTRICAO
    Quando consulto lotes simples com perfil "COORDENADOR_SUPERVISAO_NUTRICAO"
    Entao lotes simples retorna listagem paginada valida

  @perfis_lotes_simples @perfil_dilog_cronograma
  Cenario: Consultar lotes simples com perfil DILOG_CRONOGRAMA
    Quando consulto lotes simples com perfil "DILOG_CRONOGRAMA"
    Entao lotes simples retorna listagem paginada valida

  @perfis_lotes_simples @perfil_dilog_qualidade
  Cenario: Consultar lotes simples com perfil DILOG_QUALIDADE
    Quando consulto lotes simples com perfil "DILOG_QUALIDADE"
    Entao lotes simples retorna listagem paginada valida

  @perfis_lotes_simples @perfil_abastecimento
  Cenario: Consultar lotes simples com perfil ABASTECIMENTO
    Quando consulto lotes simples com perfil "ABASTECIMENTO"
    Entao lotes simples retorna listagem paginada valida

  @perfis_lotes_simples @perfil_diretor_ue
  Cenario: Consultar lotes simples com perfil DIRETOR_UE
    Quando consulto lotes simples com perfil "DIRETOR_UE"
    Entao lotes simples retorna listagem paginada valida

  @perfis_lotes_simples @perfil_codae
  Cenario: Consultar lotes simples com perfil CODAE
    Quando consulto lotes simples com perfil "CODAE"
    Entao lotes simples retorna listagem paginada valida

  @perfis_lotes_simples @perfil_gpcodae
  Cenario: Consultar lotes simples com perfil GPCODAE
    Quando consulto lotes simples com perfil "GPCODAE"
    Entao lotes simples retorna listagem paginada valida

  @perfis_lotes_simples @perfil_dre
  Cenario: Consultar lotes simples com perfil DRE
    Quando consulto lotes simples com perfil "DRE"
    Entao lotes simples retorna listagem paginada valida

  @perfis_lotes_simples @perfil_classificacoes_dieta
  Cenario: Consultar lotes simples com perfil CLASSIFICACOES_DIETA
    Quando consulto lotes simples com perfil "CLASSIFICACOES_DIETA"
    Entao lotes simples retorna listagem paginada valida

  @perfis_lotes_simples @perfil_usuario_escola_cei_admin
  Cenario: Consultar lotes simples com perfil USUARIO_ESCOLA_CEI_ADMIN
    Quando consulto lotes simples com perfil "USUARIO_ESCOLA_CEI_ADMIN"
    Entao lotes simples retorna listagem paginada valida

  @perfis_lotes_simples @perfil_medicao
  Cenario: Consultar lotes simples com perfil MEDICAO
    Quando consulto lotes simples com perfil "MEDICAO"
    Entao lotes simples retorna listagem paginada valida

  @perfis_lotes_simples @perfil_distribuidor
  Cenario: Consultar lotes simples com perfil DISTRIBUIDOR
    Quando consulto lotes simples com perfil "DISTRIBUIDOR"
    Entao lotes simples retorna listagem paginada valida

  @perfis_lotes_simples @perfil_emef
  Cenario: Consultar lotes simples com perfil EMEF
    Quando consulto lotes simples com perfil "EMEF"
    Entao lotes simples retorna listagem paginada valida

  @perfis_lotes_simples @perfil_cemei
  Cenario: Consultar lotes simples com perfil CEMEI
    Quando consulto lotes simples com perfil "CEMEI"
    Entao lotes simples retorna listagem paginada valida

  @perfis_lotes_simples @perfil_cei
  Cenario: Consultar lotes simples com perfil CEI
    Quando consulto lotes simples com perfil "CEI"
    Entao lotes simples retorna listagem paginada valida

  @perfis_lotes_simples @perfil_cci
  Cenario: Consultar lotes simples com perfil CCI
    Quando consulto lotes simples com perfil "CCI"
    Entao lotes simples retorna listagem paginada valida

  @perfis_lotes_simples @perfil_dilog_diretoria
  Cenario: Consultar lotes simples com perfil DILOG_DIRETORIA
    Quando consulto lotes simples com perfil "DILOG_DIRETORIA"
    Entao lotes simples retorna listagem paginada valida

  @perfis_lotes_simples @perfil_administrador_empresa
  Cenario: Consultar lotes simples com perfil ADMINISTRADOR_EMPRESA
    Quando consulto lotes simples com perfil "ADMINISTRADOR_EMPRESA"
    Entao lotes simples retorna listagem paginada valida

  @perfil_medicao
  Cenario: Consultar detalhe de lote simples
    Quando consulto detalhe de lote simples existente com perfil "MEDICAO"
    Entao o detalhe de lote simples corresponde ao UUID solicitado

  @perfil_medicao
  Esquema do Cenario: Consultar ou atualizar lote inexistente
    Quando executo "<metodo>" em lote simples inexistente com perfil "MEDICAO"
    Entao lotes simples retorna status 404
    Exemplos:
      | metodo |
      | GET |
      | PUT |
      | PATCH |

  @perfil_medicao
  Cenario: Excluir lote simples inexistente
    Quando executo "DELETE" em lote simples inexistente com perfil "MEDICAO"
    Entao lotes simples retorna status 404

  @perfil_medicao
  Cenario: Rejeitar cadastro de lote incompleto
    Quando cadastro lote simples sem campos obrigatorios com perfil "MEDICAO"
    Entao lotes simples informa os campos obrigatorios

  Esquema do Cenario: Exigir autenticacao para consultar lotes
    Quando consulto lotes simples com autenticacao "<acesso>"
    Entao lotes simples retorna status 401
    Exemplos:
      | acesso |
      | ausente |
      | invalida |

  @perfil_medicao
  Esquema do Cenario: Filtrar lotes simples sem correspondencia
    Quando filtro lotes simples por "<campo>" com valor "00000000-0000-0000-0000-000000000000"
    Entao lotes simples retorna lista vazia
    Exemplos:
      | campo |
      | uuid |
      | diretoria_regional__uuid |
      | terceirizada__uuid |
      | contratos_do_lote__edital__uuid |

  @perfil_medicao
  Esquema do Cenario: Rejeitar filtros UUID invalidos
    Quando filtro lotes simples por "<campo>" com valor "uuid-invalido"
    Entao lotes simples informa filtro UUID invalido
    Exemplos:
      | campo |
      | uuid |
      | diretoria_regional__uuid |
      | terceirizada__uuid |
      | contratos_do_lote__edital__uuid |

  @perfil_medicao
  Esquema do Cenario: Filtrar lotes simples usando dados existentes
    Quando filtro lotes simples pelo campo existente "<campo>"
    Entao lotes simples respeita o filtro existente
    Exemplos:
      | campo |
      | uuid |
      | diretoria_regional__uuid |
      | terceirizada__uuid |
      | contratos_do_lote__edital__uuid |
