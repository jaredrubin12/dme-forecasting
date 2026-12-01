-- CMS DME by Referring Provider and Service: typed and renamed, one row per raw row.
-- Grain: data_year + referring_npi + hcpcs_code + is_rental.

with source as (

    select * from {{ source('cms', 'cms_dme_rfr') }}

),

renamed as (

    select
        -- when
        _data_year                                         as data_year,

        -- who: the referring (ordering) provider, as reported for this data year (DQ-013)
        rfrg_npi                                           as referring_npi,
        rfrg_prvdr_ent_cd                                  as entity_code,        -- I = individual, O = organization
        rfrg_prvdr_last_name_org                           as last_name_or_org,
        rfrg_prvdr_first_name                              as first_name,
        rfrg_prvdr_mi                                      as middle_initial,
        rfrg_prvdr_crdntls                                 as credentials,

        -- where
        rfrg_prvdr_st1                                     as street_1,
        rfrg_prvdr_st2                                     as street_2,
        rfrg_prvdr_city                                    as city,
        rfrg_prvdr_state_abrvtn                            as state_code,
        rfrg_prvdr_state_fips                              as state_fips,
        coalesce(try_cast(rfrg_prvdr_state_fips as integer) between 1 and 56, false)
                                                           as is_us_state_or_dc,  -- DQ-015
        rfrg_prvdr_zip5                                    as zip5,
        rfrg_prvdr_cntry                                   as country_code,
        rfrg_prvdr_ruca_cat                                as ruca_category,      -- Urban / Rural / Unknown
        rfrg_prvdr_ruca                                    as ruca_code,
        rfrg_prvdr_ruca_desc                               as ruca_description,

        -- specialty
        rfrg_prvdr_spclty_cd                               as specialty_code,
        rfrg_prvdr_spclty_desc                             as specialty_description,
        case rfrg_prvdr_spclty_srce                        -- actual values, not the dictionary's (DQ-014)
            when 'Claim-Specialty' then 'claims'
            when 'NPPES-Specialty' then 'nppes_specialty'
            when 'NPPES-Taxonomy'  then 'nppes_taxonomy'
            else rfrg_prvdr_spclty_srce                    -- an unexpected value fails the accepted_values test
        end                                                as specialty_source,

        -- what (product)
        rbcs_lvl                                           as rbcs_level,
        rbcs_id                                            as rbcs_id,
        rbcs_desc                                          as rbcs_description,
        hcpcs_cd                                           as hcpcs_code,
        hcpcs_desc                                         as hcpcs_description,
        suplr_rentl_ind = 'Y'                              as is_rental,

        -- counts: strict casts, so a non-numeric value fails the build
        cast(tot_suplrs as integer)                        as suppliers,
        cast(tot_suplr_benes as integer)                   as beneficiaries,      -- NULL = suppressed 1-10 (DQ-012)
        cast(tot_suplr_clms as integer)                    as claims,
        cast(tot_suplr_srvcs as double)                    as services,           -- units vary by code (DQ-003)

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
