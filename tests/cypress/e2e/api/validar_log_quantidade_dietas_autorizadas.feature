# language: pt
@log_quantidade_dietas_autorizadas
Funcionalidade: Validar logs de quantidade de dietas autorizadas por perfil
  # API somente GET e sem paginacao. Consultas delimitadas por escola e mes.

  @perfis_log_dietas @perfil_coordenador_logistica
  Cenario: Consultar logs de dietas com perfil COORDENADOR_LOGISTICA
    Quando consulto logs de quantidade de dietas autorizadas com perfil "COORDENADOR_LOGISTICA"
    Entao logs de quantidade de dietas autorizadas retorna status 200
    E os logs de dietas retornam uma lista valida sem paginacao

  @perfis_log_dietas @perfil_coordenador_codae_dilog_logistica
  Cenario: Consultar logs de dietas com perfil COORDENADOR_CODAE_DILOG_LOGISTICA
    Quando consulto logs de quantidade de dietas autorizadas com perfil "COORDENADOR_CODAE_DILOG_LOGISTICA"
    Entao logs de quantidade de dietas autorizadas retorna status 200
    E os logs de dietas retornam uma lista valida sem paginacao

  @perfis_log_dietas @perfil_coordenador_supervisao_nutricao
  Cenario: Consultar logs de dietas com perfil COORDENADOR_SUPERVISAO_NUTRICAO
    Quando consulto logs de quantidade de dietas autorizadas com perfil "COORDENADOR_SUPERVISAO_NUTRICAO"
    Entao logs de quantidade de dietas autorizadas retorna status 200
    E os logs de dietas retornam uma lista valida sem paginacao

  @perfis_log_dietas @perfil_dilog_cronograma
  Cenario: Consultar logs de dietas com perfil DILOG_CRONOGRAMA
    Quando consulto logs de quantidade de dietas autorizadas com perfil "DILOG_CRONOGRAMA"
    Entao logs de quantidade de dietas autorizadas retorna status 200
    E os logs de dietas retornam uma lista valida sem paginacao

  @perfis_log_dietas @perfil_dilog_qualidade
  Cenario: Consultar logs de dietas com perfil DILOG_QUALIDADE
    Quando consulto logs de quantidade de dietas autorizadas com perfil "DILOG_QUALIDADE"
    Entao logs de quantidade de dietas autorizadas retorna status 200
    E os logs de dietas retornam uma lista valida sem paginacao

  @perfis_log_dietas @perfil_abastecimento
  Cenario: Consultar logs de dietas com perfil ABASTECIMENTO
    Quando consulto logs de quantidade de dietas autorizadas com perfil "ABASTECIMENTO"
    Entao logs de quantidade de dietas autorizadas retorna status 200
    E os logs de dietas retornam uma lista valida sem paginacao

  @perfis_log_dietas @perfil_diretor_ue
  Cenario: Consultar logs de dietas com perfil DIRETOR_UE
    Quando consulto logs de quantidade de dietas autorizadas com perfil "DIRETOR_UE"
    Entao logs de quantidade de dietas autorizadas retorna status 200
    E os logs de dietas retornam uma lista valida sem paginacao

  @perfis_log_dietas @perfil_codae
  Cenario: Consultar logs de dietas com perfil CODAE
    Quando consulto logs de quantidade de dietas autorizadas com perfil "CODAE"
    Entao logs de quantidade de dietas autorizadas retorna status 200
    E os logs de dietas retornam uma lista valida sem paginacao

  @perfis_log_dietas @perfil_gpcodae
  Cenario: Consultar logs de dietas com perfil GPCODAE
    Quando consulto logs de quantidade de dietas autorizadas com perfil "GPCODAE"
    Entao logs de quantidade de dietas autorizadas retorna status 200
    E os logs de dietas retornam uma lista valida sem paginacao

  @perfis_log_dietas @perfil_dre
  Cenario: Consultar logs de dietas com perfil DRE
    Quando consulto logs de quantidade de dietas autorizadas com perfil "DRE"
    Entao logs de quantidade de dietas autorizadas retorna status 200
    E os logs de dietas retornam uma lista valida sem paginacao

  @perfis_log_dietas @perfil_classificacoes_dieta
  Cenario: Consultar logs de dietas com perfil CLASSIFICACOES_DIETA
    Quando consulto logs de quantidade de dietas autorizadas com perfil "CLASSIFICACOES_DIETA"
    Entao logs de quantidade de dietas autorizadas retorna status 200
    E os logs de dietas retornam uma lista valida sem paginacao

  @perfis_log_dietas @perfil_usuario_escola_cei_admin
  Cenario: Consultar logs de dietas com perfil USUARIO_ESCOLA_CEI_ADMIN
    Quando consulto logs de quantidade de dietas autorizadas com perfil "USUARIO_ESCOLA_CEI_ADMIN"
    Entao logs de quantidade de dietas autorizadas retorna status 200
    E os logs de dietas retornam uma lista valida sem paginacao

  @perfis_log_dietas @perfil_medicao
  Cenario: Consultar logs de dietas com perfil MEDICAO
    Quando consulto logs de quantidade de dietas autorizadas com perfil "MEDICAO"
    Entao logs de quantidade de dietas autorizadas retorna status 200
    E os logs de dietas retornam uma lista valida sem paginacao

  @perfis_log_dietas @perfil_distribuidor
  Cenario: Consultar logs de dietas com perfil DISTRIBUIDOR
    Quando consulto logs de quantidade de dietas autorizadas com perfil "DISTRIBUIDOR"
    Entao logs de quantidade de dietas autorizadas retorna status 200
    E os logs de dietas retornam uma lista valida sem paginacao

  @perfis_log_dietas @perfil_emef
  Cenario: Consultar logs de dietas com perfil EMEF
    Quando consulto logs de quantidade de dietas autorizadas com perfil "EMEF"
    Entao logs de quantidade de dietas autorizadas retorna status 200
    E os logs de dietas retornam uma lista valida sem paginacao

  @perfis_log_dietas @perfil_cemei
  Cenario: Consultar logs de dietas com perfil CEMEI
    Quando consulto logs de quantidade de dietas autorizadas com perfil "CEMEI"
    Entao logs de quantidade de dietas autorizadas retorna status 200
    E os logs de dietas retornam uma lista valida sem paginacao

  @perfis_log_dietas @perfil_cei
  Cenario: Consultar logs de dietas com perfil CEI
    Quando consulto logs de quantidade de dietas autorizadas com perfil "CEI"
    Entao logs de quantidade de dietas autorizadas retorna status 200
    E os logs de dietas retornam uma lista valida sem paginacao

  @perfis_log_dietas @perfil_cci
  Cenario: Consultar logs de dietas com perfil CCI
    Quando consulto logs de quantidade de dietas autorizadas com perfil "CCI"
    Entao logs de quantidade de dietas autorizadas retorna status 200
    E os logs de dietas retornam uma lista valida sem paginacao

  @perfis_log_dietas @perfil_dilog_diretoria
  Cenario: Consultar logs de dietas com perfil DILOG_DIRETORIA
    Quando consulto logs de quantidade de dietas autorizadas com perfil "DILOG_DIRETORIA"
    Entao logs de quantidade de dietas autorizadas retorna status 200
    E os logs de dietas retornam uma lista valida sem paginacao

  @perfis_log_dietas @perfil_administrador_empresa
  Cenario: Consultar logs de dietas com perfil ADMINISTRADOR_EMPRESA
    Quando consulto logs de quantidade de dietas autorizadas com perfil "ADMINISTRADOR_EMPRESA"
    Entao logs de quantidade de dietas autorizadas retorna status 200
    E os logs de dietas retornam uma lista valida sem paginacao

  @autenticacao_log_dietas
  Esquema do Cenario: Exigir autenticacao para consultar logs de dietas
    Quando consulto logs de quantidade de dietas com acesso "<acesso>"
    Entao logs de quantidade de dietas autorizadas retorna status 401
    Exemplos:
      | acesso |
      | ausente |
      | invalido |

  @metodos_log_dietas @perfil_medicao
  Esquema do Cenario: Rejeitar metodos de escrita nos logs de dietas
    Quando executo metodo "<metodo>" nao publicado nos logs de dietas com perfil "MEDICAO"
    Entao logs de quantidade de dietas autorizadas retorna status 405
    Exemplos:
      | metodo |
      | POST |
      | PUT |
      | PATCH |
      | DELETE |

  @filtros_log_dietas @perfil_emef
  Esquema do Cenario: Consultar logs de dietas sem correspondencia
    Quando filtro logs de dietas pelo campo "<campo>" com valor "<valor>" e perfil "EMEF"
    Entao logs de quantidade de dietas autorizadas retorna status 200
    E os logs de dietas retornam lista vazia
    Exemplos:
      | campo | valor |
      | escola_uuid | 00000000-0000-0000-0000-000000000000 |
      | periodo_escolar | 00000000-0000-0000-0000-000000000000 |
      | nome_periodo_escolar | PERIODO_CYPRESS_INEXISTENTE_987654321 |
      | classificacao | 2147483647 |

  @filtros_log_dietas @perfil_emef
  Esquema do Cenario: Rejeitar filtros UUID malformados
    Quando filtro logs de dietas pelo campo "<campo>" com valor "uuid-invalido" e perfil "EMEF"
    Entao logs de quantidade de dietas autorizadas retorna status 400
    E os logs de dietas informam erro no filtro UUID
    Exemplos:
      | campo |
      | escola_uuid |
      | periodo_escolar |

  @filtros_log_dietas @perfil_emef
  Esquema do Cenario: Filtrar logs de dietas por dados existentes
    Quando filtro logs de dietas por "<filtro>" usando dados existentes com perfil "EMEF"
    Entao logs de quantidade de dietas autorizadas retorna status 200
    E os logs de dietas respeitam os filtros selecionados
    Exemplos:
      | filtro |
      | classificacao |
      | periodo |
      | nome_periodo |
      | segmento |
      | combinado |

  @filtros_log_dietas @perfil_emef
  Esquema do Cenario: Filtrar logs de dietas por unificado
    Quando consulto logs de dietas com unificado "<unificado>" e perfil "EMEF"
    Entao logs de quantidade de dietas autorizadas retorna status 200
    E os logs de dietas respeitam o filtro de unificado
    Exemplos:
      | unificado |
      | true |
      | false |
