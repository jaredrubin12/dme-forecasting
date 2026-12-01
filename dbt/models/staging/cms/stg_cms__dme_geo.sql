-- CMS DME by Geography and Service: typed and renamed, one row per raw row.
-- Grain: data_year + geography_key + hcpcs_code + is_rental.

with source as (

    select * from {{ source('cms', 'cms_dme_geo') }}

),

renamed as (

    select
        -- when and where
        _data_year                                         as data_year,
        rfrg_prvdr_geo_lvl                                 as geography_level,
        rfrg_prvdr_geo_cd                                  as state_fips,
        case
            when rfrg_prvdr_geo_lvl = 'National' then 'NATIONAL'
            when rfrg_prvdr_geo_cd is null then 'UNSPECIFIED'      -- DQ-004
            else rfrg_prvdr_geo_cd
        end                                                as geography_key,
        coalesce(rfrg_prvdr_geo_desc, 'Unspecified')       as geography_name,

        -- what (product)
        rbcs_lvl                                           as rbcs_level,
        rbcs_id                                            as rbcs_id,
        rbcs_desc                                         as rbcs_description,
        hcpcs_cd                                           as hcpcs_code,
        hcpcs_desc                                         as hcpcs_description,
        suplr_rentl_ind = 'Y'                              as is_rental,

        -- counts: strict casts, so a non-numeric value fails the build instead of becoming NULL
        cast(tot_rfrg_prvdrs as integer)                   as referring_providers,
        cast(tot_suplrs as integer)                        as suppliers,
        cast(tot_suplr_benes as integer)                   as beneficiaries,  -- NULL = suppressed 1-10 (DQ-002)
        cast(tot_suplr_clms as integer)                    as claims,
        cast(tot_suplr_srvcs as double)                    as services,       -- units vary by code (DQ-003)

        -- averages per service, as published
        cast(avg_suplr_sbmtd_chrg as double)               as avg_submitted_charge,
        cast(avg_suplr_mdcr_alowd_amt as double)           as avg_allowed_amount,
        cast(avg_suplr_mdcr_pymt_amt as double)            as avg_payment_amount,
        cast(avg_suplr_mdcr_stdzd_amt as double)           as avg_standardized_payment,

        -- lineage
        _source_file                                       as source_file,
        _loaded_at                                         as loaded_at

    from source

),

final as (

    select
        *,
        -- totals = average x services (DQ-003); these are the additive dollar measures
        avg_submitted_charge * services                    as total_submitted_charges,
        avg_allowed_amount * services                      as total_allowed_amount,
        avg_payment_amount * services                      as total_payment_amount,
        avg_standardized_payment * services                as total_standardized_payment
    from renamed

)

select * from final
