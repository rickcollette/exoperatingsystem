* Banked SDFS and DOS 2/MyDOS state. File operations share the EOSFS cache,
* while foreign-only metadata lives in the 128 bytes reclaimed from the
* library's filespec retry plus the existing MEMLO headroom.
dv_szlo .ds NDRV
dv_szhi .ds NDRV
dv_shf .ds NDRV
dv_ments .ds NDRV
dv_bitslo .ds NDRV
fc_dmlo .ds NFCB1
fc_dmhi .ds NFCB1
fc_eplo .ds NFCB1
fc_ephi .ds NFCB1
fc_pat .ds NFCB*11
fs_py .ds 1
d_m .ds 1
d_ent .ds 1
d_bpok .ds 1
d_pat .ds 11
d_pats .ds 11
d_nm .ds 11
d_buf .ds 1
d_s .ds 2
d_b .ds 1
d_bo .ds 1
d_fr .ds 1
d_c .ds 1
d_m2 .ds 2
d_op .ds 1
d_hits .ds 1
d_wr .ds 1
dv_fs .ds NDRV
d_base .ds 2
d_raw .ds 1
fs_ent2 .ds 23
tr_i .ds 1
d_db .ds 1
d_sv .ds 3
d_nn .ds 1
d_note .ds 1
ix_t .ds 2                   ; banked copy scratch
ix_m .ds 3                   ; legacy EOSFS branches in the SDFS bank
ix_v .ds 1
ix_cs .ds 2
ix_p .ds 2
FL_NEW equ $02                ; DOS 2: current sector is new, not cached
