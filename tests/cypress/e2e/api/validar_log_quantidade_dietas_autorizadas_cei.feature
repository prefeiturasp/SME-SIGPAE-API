# language: pt
@log_quantidade_dietas_autorizadas_cei
Funcionalidade: Validar logs CEI de quantidade de dietas autorizadas por perfil
 
  @perfis_log_dietas_cei @perfil_coordenador_logistica
  Cenario: Consultar logs CEI de dietas com perfil COORDENADOR_LOGISTICA
    Quando consulto logs CEI de quantidade de dietas autorizadas com perfil "COORDENADOR_LOGISTICA"
    Entao logs CEI de quantidade de dietas autorizadas retorna status 200
    E os logs CEI de dietas retornam uma lista valida sem paginacao

  @perfis_log_dietas_cei @perfil_coordenador_codae_dilog_logistica
  Cenario: Consultar logs CEI de dietas com perfil COORDENADOR_CODAE_DILOG_LOGISTICA
    Quando consulto logs CEI de quantidade de dietas autorizadas com perfil "COORDENADOR_CODAE_DILOG_LOGISTICA"
    Entao logs CEI de quantidade de dietas autorizadas retorna status 200
    E os logs CEI de dietas retornam uma lista valida sem paginacao

  @perfis_log_dietas_cei @perfil_coordenador_supervisao_nutricao
  Cenario: Consultar logs CEI de dietas com perfil COORDENADOR_SUPERVISAO_NUTRICAO
    Quando consulto logs CEI de quantidade de dietas autorizadas com perfil "COORDENADOR_SUPERVISAO_NUTRICAO"
    Entao logs CEI de quantidade de dietas autorizadas retorna status 200
    E os logs CEI de dietas retornam uma lista valida sem paginacao

  @perfis_log_dietas_cei @perfil_dilog_cronograma
  Cenario: Consultar logs CEI de dietas com perfil DILOG_CRONOGRAMA
    Quando consulto logs CEI de quantidade de dietas autorizadas com perfil "DILOG_CRONOGRAMA"
    Entao logs CEI de quantidade de dietas autorizadas retorna status 200
    E os logs CEI de dietas retornam uma lista valida sem paginacao

  @perfis_log_dietas_cei @perfil_dilog_qualidade
  Cenario: Consultar logs CEI de dietas com perfil DILOG_QUALIDADE
    Quando consulto logs CEI de quantidade de dietas autorizadas com perfil "DILOG_QUALIDADE"
    Entao logs CEI de quantidade de dietas autorizadas retorna status 200
    E os logs CEI de dietas retornam uma lista valida sem paginacao

  @perfis_log_dietas_cei @perfil_abastecimento
  Cenario: Consultar logs CEI de dietas com perfil ABASTECIMENTO
    Quando consulto logs CEI de quantidade de dietas autorizadas com perfil "ABASTECIMENTO"
    Entao logs CEI de quantidade de dietas autorizadas retorna status 200
    E os logs CEI de dietas retornam uma lista valida sem paginacao

  @perfis_log_dietas_cei @perfil_diretor_ue
  Cenario: Consultar logs CEI de dietas com perfil DIRETOR_UE
    Quando consulto logs CEI de quantidade de dietas autorizadas com perfil "DIRETOR_UE"
    Entao logs CEI de quantidade de dietas autorizadas retorna status 200
    E os logs CEI de dietas retornam uma lista valida sem paginacao

  @perfis_log_dietas_cei @perfil_codae
  Cenario: Consultar logs CEI de dietas com perfil CODAE
    Quando consulto logs CEI de quantidade de dietas autorizadas com perfil "CODAE"
    Entao logs CEI de quantidade de dietas autorizadas retorna status 200
    E os logs CEI de dietas retornam uma lista valida sem paginacao

  @perfis_log_dietas_cei @perfil_gpcodae
  Cenario: Consultar logs CEI de dietas com perfil GPCODAE
    Quando consulto logs CEI de quantidade de dietas autorizadas com perfil "GPCODAE"
    Entao logs CEI de quantidade de dietas autorizadas retorna status 200
    E os logs CEI de dietas retornam uma lista valida sem paginacao

  @perfis_log_dietas_cei @perfil_dre
  Cenario: Consultar logs CEI de dietas com perfil DRE
    Quando consulto logs CEI de quantidade de dietas autorizadas com perfil "DRE"
    Entao logs CEI de quantidade de dietas autorizadas retorna status 200
    E os logs CEI de dietas retornam uma lista valida sem paginacao

  @perfis_log_dietas_cei @perfil_classificacoes_dieta
  Cenario: Consultar logs CEI de dietas com perfil CLASSIFICACOES_DIETA
    Quando consulto logs CEI de quantidade de dietas autorizadas com perfil "CLASSIFICACOES_DIETA"
    Entao logs CEI de quantidade de dietas autorizadas retorna status 200
    E os logs CEI de dietas retornam uma lista valida sem paginacao

  @perfis_log_dietas_cei @perfil_usuario_escola_cei_admin
  Cenario: Consultar logs CEI de dietas com perfil USUARIO_ESCOLA_CEI_ADMIN
    Quando consulto logs CEI de quantidade de dietas autorizadas com perfil "USUARIO_ESCOLA_CEI_ADMIN"
    Entao logs CEI de quantidade de dietas autorizadas retorna status 200
    E os logs CEI de dietas retornam uma lista valida sem paginacao

  @perfis_log_dietas_cei @perfil_medicao
  Cenario: Consultar logs CEI de dietas com perfil MEDICAO
    Quando consulto logs CEI de quantidade de dietas autorizadas com perfil "MEDICAO"
    Entao logs CEI de quantidade de dietas autorizadas retorna status 200
    E os logs CEI de dietas retornam uma lista valida sem paginacao

  @perfis_log_dietas_cei @perfil_distribuidor
  Cenario: Consultar logs CEI de dietas com perfil DISTRIBUIDOR
    Quando consulto logs CEI de quantidade de dietas autorizadas com perfil "DISTRIBUIDOR"
    Entao logs CEI de quantidade de dietas autorizadas retorna status 200
    E os logs CEI de dietas retornam uma lista valida sem paginacao

  @perfis_log_dietas_cei @perfil_emef
  Cenario: Consultar logs CEI de dietas com perfil EMEF
    Quando consulto logs CEI de quantidade de dietas autorizadas com perfil "EMEF"
    Entao logs CEI de quantidade de dietas autorizadas retorna status 200
    E os logs CEI de dietas retornam uma lista valida sem paginacao

  @perfis_log_dietas_cei @perfil_cemei
  Cenario: Consultar logs CEI de dietas com perfil CEMEI
    Quando consulto logs CEI de quantidade de dietas autorizadas com perfil "CEMEI"
    Entao logs CEI de quantidade de dietas autorizadas retorna status 200
    E os logs CEI de dietas retornam uma lista valida sem paginacao

  @perfis_log_dietas_cei @perfil_cei
  Cenario: Consultar logs CEI de dietas com perfil CEI
    Quando consulto logs CEI de quantidade de dietas autorizadas com perfil "CEI"
    Entao logs CEI de quantidade de dietas autorizadas retorna status 200
    E os logs CEI de dietas retornam uma lista valida sem paginacao

  @perfis_log_dietas_cei @perfil_cci
  Cenario: Consultar logs CEI de dietas com perfil CCI
    Quando consulto logs CEI de quantidade de dietas autorizadas com perfil "CCI"
    Entao logs CEI de quantidade de dietas autorizadas retorna status 200
    E os logs CEI de dietas retornam uma lista valida sem paginacao

  @perfis_log_dietas_cei @perfil_dilog_diretoria
  Cenario: Consultar logs CEI de dietas com perfil DILOG_DIRETORIA
    Quando consulto logs CEI de quantidade de dietas autorizadas com perfil "DILOG_DIRETORIA"
    Entao logs CEI de quantidade de dietas autorizadas retorna status 200
    E os logs CEI de dietas retornam uma lista valida sem paginacao

  @perfis_log_dietas_cei @perfil_administrador_empresa
  Cenario: Consultar logs CEI de dietas com perfil ADMINISTRADOR_EMPRESA
    Quando consulto logs CEI de quantidade de dietas autorizadas com perfil "ADMINISTRADOR_EMPRESA"
    Entao logs CEI de quantidade de dietas autorizadas retorna status 200
    E os logs CEI de dietas retornam uma lista valida sem paginacao

  @autenticacao_log_dietas_cei
  Esquema do Cenario: Exigir autenticacao para consultar logs CEI de dietas
    Quando consulto logs CEI de quantidade de dietas com acesso "<acesso>"
    Entao logs CEI de quantidade de dietas autorizadas retorna status 401
    Exemplos:
      | acesso |
      | ausente |
      | invalido |

  @metodos_log_dietas_cei @perfil_medicao
  Esquema do Cenario: Rejeitar metodos de escrita nos logs CEI de dietas
    Quando executo metodo "<metodo>" nao publicado nos logs CEI de dietas com perfil "MEDICAO"
    Entao logs CEI de quantidade de dietas autorizadas retorna status 405
    Exemplos:
      | metodo |
      | POST |
      | PUT |
      | PATCH |
      | DELETE |

  @filtros_log_dietas_cei @perfil_cei
  Esquema do Cenario: Consultar logs CEI de dietas sem correspondencia
    Quando filtro logs CEI de dietas pelo campo "<campo>" com valor "<valor>" e perfil "CEI"
    Entao logs CEI de quantidade de dietas autorizadas retorna status 200
    E os logs CEI de dietas retornam lista vazia
    Exemplos:
      | campo | valor |
      | escola_uuid | 00000000-0000-0000-0000-000000000000 |
      | periodo_escolar | 00000000-0000-0000-0000-000000000000 |
      | nome_periodo_escolar | PERIODO_CYPRESS_INEXISTENTE_987654321 |
      | classificacao | 2147483647 |

  @filtros_log_dietas_cei @perfil_cei
  Esquema do Cenario: Rejeitar filtros UUID malformados
    Quando filtro logs CEI de dietas pelo campo "<campo>" com valor "uuid-invalido" e perfil "CEI"
    Entao logs CEI de quantidade de dietas autorizadas retorna status 400
    E os logs CEI de dietas informam erro no filtro UUID
    Exemplos:
      | campo |
      | escola_uuid |
      | periodo_escolar |

  @filtros_log_dietas_cei @perfil_cei
  Esquema do Cenario: Filtrar logs CEI de dietas por dados existentes
    Quando filtro logs CEI de dietas por "<filtro>" usando dados existentes com perfil "CEI"
    Entao logs CEI de quantidade de dietas autorizadas retorna status 200
    E os logs CEI de dietas respeitam os filtros selecionados
    Exemplos:
      | filtro |
      | classificacao |
      | nome_periodo |
      | combinado |

  @filtros_log_dietas_cei @perfil_cei
  Esquema do Cenario: Filtrar logs CEI de dietas por unificado
    Quando consulto logs CEI de dietas com unificado "<unificado>" e perfil "CEI"
    Entao logs CEI de quantidade de dietas autorizadas retorna status 200
    E os logs CEI de dietas respeitam o filtro de unificado
    Exemplos:
      | unificado |
      | true |
      | false |
