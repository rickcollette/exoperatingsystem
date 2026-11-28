; Exercise all eight DSK: slots, then interleave searches and regular writers.
FFIRST   smb 'FFIRST'
FNEXT    smb 'FNEXT'
FOPEN    smb 'FOPEN'
FPUTC    smb 'FPUTC'
FCLOSE   smb 'FCLOSE'
FILE_P   smb 'FILE_P'
PRINTF   smb 'PRINTF'
U_FAIL   smb 'U_FAIL'

file_id  equ $0760
mode     equ $0778
scan     equ $0779
attr     equ $077A
dentry   equ $0789
EOL      equ $9B

        blk reloc main
start   lda #0
        sta slot
        sta scan
        lda pattern_ptr
        sta FILE_P
        lda pattern_ptr+1
        sta FILE_P+1
find    jsr digit
        sta pattern+1
        jsr FFIRST
        ldx slot
        lda file_id
        sta handles,x
        inc slot
        lda slot
        cmp #8
        bcc find

        lda #0
        sta slot
next    jsr select
        jsr verify_next
        lda slot
        and #1
        bne keep
        jsr FCLOSE
        jsr digit
        sta output+3
        lda output_ptr
        sta FILE_P
        lda output_ptr+1
        sta FILE_P+1
        lda #8
        sta mode
        lda #0
        sta scan
        sta attr
        jsr FOPEN
        ldx slot
        lda file_id
        sta handles,x
        jsr digit
        jsr FPUTC
        lda #EOL
        jsr FPUTC
keep    inc slot
        lda slot
        cmp #8
        bcc next

        lda #0
        sta slot
close   jsr select
        lda slot
        and #1
        beq finish
        jsr verify_next
finish  jsr FCLOSE
        inc slot
        lda slot
        cmp #8
        bcc close
        jsr PRINTF
        dta c'8 FCB slots checked',EOL,0
        rts

select  ldx slot
        lda handles,x
        sta file_id
        rts
digit   lda slot
        ora #'0'
        rts
verify_next jsr FNEXT
        bmi fail
        jsr digit
        cmp dentry+8
        bne fail
        rts
fail    lda #156
        jmp U_FAIL

slot    dta b(0)
handles :8 dta b(0)
pattern dta c'S0*',EOL
output  dta c'out0',EOL
pattern_ptr dta a(pattern)
output_ptr dta a(output)

        blk update address
        blk update symbols
