; The BW-DOS signature selects its page-7 environment. Open a raw directory
; whose 64-byte path fills the CIO parser's legacy filename limit.
CIOV    equ $E456
ICCOM   equ $0342
ICBAL   equ $0344
ICBAH   equ $0345
ICBLL   equ $0348
ICBLH   equ $0349
ICAX1   equ $034A
DOSVEC  equ $000A
RESULT  equ $3100

        org $3000
start   lda $0700
        cmp #'S'
        bne failed
        lda $0703
        cmp #'B'
        bne failed
        lda DOSVEC
        cmp #$26
        bne failed
        lda DOSVEC+1
        cmp #$07
        bne failed
        ldx #$10
        lda #<dirname
        sta ICBAL,x
        lda #>dirname
        sta ICBAH,x
        lda #0
        sta ICBLL,x
        sta ICBLH,x
        lda #36
        sta ICAX1,x
        lda #3
        sta ICCOM,x
        jsr CIOV
        bmi failed
        lda #12
        sta ICCOM,x
        jsr CIOV
        bmi failed
        lda #1
        sta RESULT
        rts
failed  lda #0
        sta RESULT
        rts
dirname dta c'D1:/aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa/bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb',b($9B)
        run start
