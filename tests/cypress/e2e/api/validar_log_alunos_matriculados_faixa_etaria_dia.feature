# language: pt
@log_alunos_matriculados_faixa_etaria_dia
Funcionalidade: Validar logs de alunos matriculados por faixa etaria e dia
 
  @perfis_log_alunos_faixa_dia @perfil_coordenador_logistica
  Cenario: Consultar logs de alunos com perfil COORDENADOR_LOGISTICA
    Quando consulto logs de alunos por faixa etaria e dia com perfil "COORDENADOR_LOGISTICA"
    Entao logs de alunos por faixa etaria e dia retorna status 200
    E os logs de alunos retornam uma lista valida sem paginacao

  @perfis_log_alunos_faixa_dia @perfil_coordenador_codae_dilog_logistica
  Cenario: Consultar logs de alunos com perfil COORDENADOR_CODAE_DILOG_LOGISTICA
    Quando consulto logs de alunos por faixa etaria e dia com perfil "COORDENADOR_CODAE_DILOG_LOGISTICA"
    Entao logs de alunos por faixa etaria e dia retorna status 200
    E os logs de alunos retornam uma lista valida sem paginacao

  @perfis_log_alunos_faixa_dia @perfil_coordenador_supervisao_nutricao
  Cenario: Consultar logs de alunos com perfil COORDENADOR_SUPERVISAO_NUTRICAO
    Quando consulto logs de alunos por faixa etaria e dia com perfil "COORDENADOR_SUPERVISAO_NUTRICAO"
    Entao logs de alunos por faixa etaria e dia retorna status 200
    E os logs de alunos retornam uma lista valida sem paginacao

  @perfis_log_alunos_faixa_dia @perfil_dilog_cronograma
  Cenario: Consultar logs de alunos com perfil DILOG_CRONOGRAMA
    Quando consulto logs de alunos por faixa etaria e dia com perfil "DILOG_CRONOGRAMA"
    Entao logs de alunos por faixa etaria e dia retorna status 200
    E os logs de alunos retornam uma lista valida sem paginacao

  @perfis_log_alunos_faixa_dia @perfil_dilog_qualidade
  Cenario: Consultar logs de alunos com perfil DILOG_QUALIDADE
    Quando consulto logs de alunos por faixa etaria e dia com perfil "DILOG_QUALIDADE"
    Entao logs de alunos por faixa etaria e dia retorna status 200
    E os logs de alunos retornam uma lista valida sem paginacao

  @perfis_log_alunos_faixa_dia @perfil_abastecimento
  Cenario: Consultar logs de alunos com perfil ABASTECIMENTO
    Quando consulto logs de alunos por faixa etaria e dia com perfil "ABASTECIMENTO"
    Entao logs de alunos por faixa etaria e dia retorna status 200
    E os logs de alunos retornam uma lista valida sem paginacao

  @perfis_log_alunos_faixa_dia @perfil_diretor_ue
  Cenario: Consultar logs de alunos com perfil DIRETOR_UE
    Quando consulto logs de alunos por faixa etaria e dia com perfil "DIRETOR_UE"
    Entao logs de alunos por faixa etaria e dia retorna status 200
    E os logs de alunos retornam uma lista valida sem paginacao

  @perfis_log_alunos_faixa_dia @perfil_codae
  Cenario: Consultar logs de alunos com perfil CODAE
    Quando consulto logs de alunos por faixa etaria e dia com perfil "CODAE"
    Entao logs de alunos por faixa etaria e dia retorna status 200
    E os logs de alunos retornam uma lista valida sem paginacao

  @perfis_log_alunos_faixa_dia @perfil_gpcodae
  Cenario: Consultar logs de alunos com perfil GPCODAE
    Quando consulto logs de alunos por faixa etaria e dia com perfil "GPCODAE"
    Entao logs de alunos por faixa etaria e dia retorna status 200
    E os logs de alunos retornam uma lista valida sem paginacao

  @perfis_log_alunos_faixa_dia @perfil_dre
  Cenario: Consultar logs de alunos com perfil DRE
    Quando consulto logs de alunos por faixa etaria e dia com perfil "DRE"
    Entao logs de alunos por faixa etaria e dia retorna status 200
    E os logs de alunos retornam uma lista valida sem paginacao

  @perfis_log_alunos_faixa_dia @perfil_classificacoes_dieta
  Cenario: Consultar logs de alunos com perfil CLASSIFICACOES_DIETA
    Quando consulto logs de alunos por faixa etaria e dia com perfil "CLASSIFICACOES_DIETA"
    Entao logs de alunos por faixa etaria e dia retorna status 200
    E os logs de alunos retornam uma lista valida sem paginacao

  @perfis_log_alunos_faixa_dia @perfil_usuario_escola_cei_admin
  Cenario: Consultar logs de alunos com perfil USUARIO_ESCOLA_CEI_ADMIN
    Quando consulto logs de alunos por faixa etaria e dia com perfil "USUARIO_ESCOLA_CEI_ADMIN"
    Entao logs de alunos por faixa etaria e dia retorna status 200
    E os logs de alunos retornam uma lista valida sem paginacao

  @perfis_log_alunos_faixa_dia @perfil_medicao
  Cenario: Consultar logs de alunos com perfil MEDICAO
    Quando consulto logs de alunos por faixa etaria e dia com perfil "MEDICAO"
    Entao logs de alunos por faixa etaria e dia retorna status 200
    E os logs de alunos retornam uma lista valida sem paginacao

  @perfis_log_alunos_faixa_dia @perfil_distribuidor
  Cenario: Consultar logs de alunos com perfil DISTRIBUIDOR
    Quando consulto logs de alunos por faixa etaria e dia com perfil "DISTRIBUIDOR"
    Entao logs de alunos por faixa etaria e dia retorna status 200
    E os logs de alunos retornam uma lista valida sem paginacao

  @perfis_log_alunos_faixa_dia @perfil_emef
  Cenario: Consultar logs de alunos com perfil EMEF
    Quando consulto logs de alunos por faixa etaria e dia com perfil "EMEF"
    Entao logs de alunos por faixa etaria e dia retorna status 200
    E os logs de alunos retornam uma lista valida sem paginacao

  @perfis_log_alunos_faixa_dia @perfil_cemei
  Cenario: Consultar logs de alunos com perfil CEMEI
    Quando consulto logs de alunos por faixa etaria e dia com perfil "CEMEI"
    Entao logs de alunos por faixa etaria e dia retorna status 200
    E os logs de alunos retornam uma lista valida sem paginacao

  @perfis_log_alunos_faixa_dia @perfil_cei
  Cenario: Consultar logs de alunos com perfil CEI
    Quando consulto logs de alunos por faixa etaria e dia com perfil "CEI"
    Entao logs de alunos por faixa etaria e dia retorna status 200
    E os logs de alunos retornam uma lista valida sem paginacao

  @perfis_log_alunos_faixa_dia @perfil_cci
  Cenario: Consultar logs de alunos com perfil CCI
    Quando consulto logs de alunos por faixa etaria e dia com perfil "CCI"
    Entao logs de alunos por faixa etaria e dia retorna status 200
    E os logs de alunos retornam uma lista valida sem paginacao

  @perfis_log_alunos_faixa_dia @perfil_dilog_diretoria
  Cenario: Consultar logs de alunos com perfil DILOG_DIRETORIA
    Quando consulto logs de alunos por faixa etaria e dia com perfil "DILOG_DIRETORIA"
    Entao logs de alunos por faixa etaria e dia retorna status 200
    E os logs de alunos retornam uma lista valida sem paginacao

  @perfis_log_alunos_faixa_dia @perfil_administrador_empresa
  Cenario: Consultar logs de alunos com perfil ADMINISTRADOR_EMPRESA
    Quando consulto logs de alunos por faixa etaria e dia com perfil "ADMINISTRADOR_EMPRESA"
    Entao logs de alunos por faixa etaria e dia retorna status 200
    E os logs de alunos retornam uma lista valida sem paginacao

  @autenticacao_log_alunos_faixa_dia
  Esquema do Cenario: Exigir autenticacao para consultar logs de alunos
    Quando consulto logs de alunos por faixa etaria e dia com acesso "<acesso>"
    Entao logs de alunos por faixa etaria e dia retorna status 401
    Exemplos:
      | acesso |
      | ausente |
      | invalido |

  @metodos_log_alunos_faixa_dia @perfil_medicao
  Esquema do Cenario: Rejeitar metodos de escrita nao publicados
    Quando executo metodo "<metodo>" nao publicado nos logs de alunos com perfil "MEDICAO"
    Entao logs de alunos por faixa etaria e dia retorna status 405
    Exemplos:
      | metodo |
      | POST |
      | PUT |
      | PATCH |
      | DELETE |

  @filtros_log_alunos_faixa_dia @perfil_cei
  Cenario: Consultar escola sem logs correspondentes
    Quando filtro logs de alunos pelo campo "escola_uuid" com valor "00000000-0000-0000-0000-000000000000" e perfil "CEI"
    Entao logs de alunos por faixa etaria e dia retorna status 200
    E os logs de alunos retornam lista vazia

  @filtros_log_alunos_faixa_dia @perfil_cei
  Cenario: Rejeitar UUID de escola malformado
    Quando filtro logs de alunos pelo campo "escola_uuid" com valor "uuid-invalido" e perfil "CEI"
    Entao logs de alunos por faixa etaria e dia retorna status 400
    E os logs de alunos informam escola UUID invalida

  @filtros_log_alunos_faixa_dia @perfil_cei
  Cenario: Consultar periodo escolar inexistente
    Quando filtro logs de alunos pelo campo "nome_periodo_escolar" com valor "PERIODO_CYPRESS_INEXISTENTE_987654321" e perfil "CEI"
    Entao logs de alunos por faixa etaria e dia retorna status 200
    E os logs de alunos retornam lista vazia

  @filtros_log_alunos_faixa_dia @perfil_cei
  Esquema do Cenario: Filtrar logs por dados existentes
    Quando filtro logs de alunos por "<filtro>" a partir de registro existente com perfil "CEI"
    Entao logs de alunos por faixa etaria e dia retorna status 200
    E os logs de alunos respeitam os filtros solicitados
    Exemplos:
      | filtro |
      | periodo |
      | dias |
      | combinado |
